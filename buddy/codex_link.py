"""Codex App Server stdio client and read-only activity monitor."""
import asyncio
import contextlib
import json
import os
import sqlite3
import time
import uuid
import zlib
from pathlib import Path
from wire import Panel, IDLE, WORK, WAIT, DONE, STOP, FAILED, SENT

STAGES = {
    'commandexecution':'执行命令', 'filechange':'修改文件', 'websearch':'搜索资料',
    'mcptoolcall':'调用工具', 'agentmessage':'整理回复', 'imageview':'查看图片',
    'usermessage':'接收指令', 'dynamictoolcall':'调用工具', 'contextcompaction':'整理上下文',
}
END = {'completed':DONE, 'interrupted':STOP, 'failed':FAILED}


def task_number(turn):
    return zlib.crc32(turn.encode()) or 1


def stage(name):
    return STAGES.get(str(name).lower(), '处理中')


def clean(text):
    return ''.join(c for c in text if c.isprintable() or c == '\n').strip()


class Server:
    def __init__(self, notify):
        self.notify = notify
        self.pending = {}
        self.seq = 0
        self.closed = asyncio.Event()
        self.prompts = {}
        self.prompt_lock = asyncio.Lock()
        self.approval_allowed = lambda p: False

    async def start(self):
        env = os.environ.copy()
        env.pop('CODEX_THREAD_ID', None)
        self.proc = await asyncio.create_subprocess_exec(
            'codex','app-server','--stdio', env=env, stdin=-1,stdout=-1,stderr=-3,
            limit=32 * 1024 * 1024)
        self.reader = asyncio.create_task(self.read())
        await self.call('initialize', {'clientInfo':{'name':'round_buddy','version':'0.9.4'},
                                     'capabilities':{'experimentalApi':True}})
        self.write({'method':'initialized','params':{}})

    def write(self, msg):
        self.proc.stdin.write(json.dumps(msg,ensure_ascii=False).encode()+b'\n')

    async def call(self, method, params, timeout=30):
        self.seq += 1
        key = self.seq
        future = self.pending[key] = asyncio.get_running_loop().create_future()
        try:
            self.write({'method':method,'params':params,'id':key})
            await self.proc.stdin.drain()
            return await asyncio.wait_for(future,timeout)
        finally:
            self.pending.pop(key,None)

    async def read(self):
        try:
            async for line in self.proc.stdout:
                try: obj = json.loads(line)
                except ValueError: continue
                key, method = obj.get('id'), obj.get('method')
                if method:
                    if 'id' in obj:
                        params=obj.get('params') or {}
                        prompt=asyncio.create_task(self.respond(key,method,params))
                        self.prompts[key]=prompt
                        prompt.add_done_callback(lambda t,k=key:self.prompts.pop(k,None))
                    elif method=='serverRequest/resolved':
                        task=self.prompts.get(obj.get('params',{}).get('requestId'))
                        if task:task.cancel()
                    self.notify(method,obj.get('params') or {})
                else:
                    fut = self.pending.get(key)
                    if fut and not fut.done():
                        if 'error' in obj:
                            fut.set_exception(RuntimeError(str(obj['error'].get('code','RPC error'))))
                        else:
                            fut.set_result(obj.get('result',{}))
        finally:
            self.closed.set()
            for f in self.pending.values():
                if not f.done(): f.set_exception(ConnectionError('Codex 已断开'))

    async def respond(self,key,method,p):
        command=method=='item/commandExecution/requestApproval'
        file=method=='item/fileChange/requestApproval'
        permission=method=='item/permissions/requestApproval'
        if not (command or file or permission):
            self.write({'id':key,'error':{'code':-32601,'message':'Unsupported by RoundOS'}})
            return
        allow=False
        detail={k:p[k] for k in ('cwd','command','grantRoot','permissions','additionalPermissions',
                                 'networkApprovalContext','reason') if p.get(k) is not None}
        concrete=bool((command and (p.get('command') or p.get('networkApprovalContext'))) or
                      (file and p.get('grantRoot')) or (permission and p.get('permissions')))
        permitted='accept' in (p.get('availableDecisions') or ['accept'])
        if concrete and permitted and self.approval_allowed(p):
            async with self.prompt_lock:
                child=None
                try:
                    self.notify('buddy/wait',p)
                    executable=Path(__file__).resolve().parent.parent/'.cache/buddy-approval'
                    child=await asyncio.create_subprocess_exec(str(executable),stdin=-1,stdout=-1,stderr=-3)
                    message=method+'\n'+json.dumps(detail,ensure_ascii=False,indent=2)
                    result,_=await asyncio.wait_for(child.communicate(message.encode()),120)
                    allow=child.returncode==0 and result.strip()==b'once' and self.approval_allowed(p)
                except (OSError,TimeoutError):pass
                finally:
                    if child and child.returncode is None:
                        child.kill()
                        await child.wait()
                    self.notify('buddy/continue',p)
        response={'decision':'accept' if allow else 'decline'}
        if permission:
            response={'permissions':p['permissions'] if allow else {},'scope':'turn'}
        self.write({'id':key,'result':response})

    async def close(self):
        if not hasattr(self, 'proc'): return
        for task in self.prompts.values():task.cancel()
        await asyncio.gather(*self.prompts.values(),return_exceptions=True)
        self.proc.stdin.close()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self.proc.wait(),3)
        if self.proc.returncode is None:
            self.proc.terminate()
            await self.proc.wait()
        await asyncio.gather(self.reader,return_exceptions=True)


class OnDemandServer:
    """Share one short-lived CLI for lookups and queue submissions, never for running turns."""
    def __init__(self, notify, idle=6):
        self.notify = notify
        self.idle = idle
        self.lock = asyncio.Lock()
        self.server = None
        self.timer = None
        self.users = 0
        self.closing = set()

    def retire(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        if self.server:
            task = asyncio.create_task(self.server.close())
            self.closing.add(task)
            task.add_done_callback(self.closing.discard)
            self.server = None

    async def call(self, method, params, timeout=30):
        async with self.lock:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            if self.server and self.server.closed.is_set():
                self.retire()
            if self.server is None:
                server = Server(self.notify)
                try:
                    await server.start()
                except BaseException:
                    await server.close()
                    raise
                self.server = server
            server = self.server
            self.users += 1
        try:
            # In particular, never retry a queue/add with an uncertain receipt.
            return await server.call(method, params, timeout)
        finally:
            self.users -= 1
            if not self.users and self.server is not None:
                self.timer = asyncio.get_running_loop().call_later(self.idle, self.retire)

    async def close(self):
        self.retire()
        await asyncio.gather(*self.closing, return_exceptions=True)


class Voice:
    """Private execution path for --separate and the synthetic --test only."""
    def __init__(self, workspace, update, test=False):
        self.workspace, self.update, self.test = workspace, update, test
        self.project_id = None
        self.thread = self.turn = ''
        self.panel = Panel()
        self.ended = asyncio.Event()
        self.result = ''
        self.finished = 0

    async def send(self, server, text):
        if not self.workspace.is_dir():raise RuntimeError('项目目录不可用')
        if not self.thread:
            result = await server.call('thread/start', {
                'cwd':str(self.workspace), 'approvalPolicy':'on-request','approvalsReviewer':'user',
                'sandbox':'read-only' if self.test else 'workspace-write',
                'ephemeral':self.test,
                **({'projectId':self.project_id} if self.project_id and not self.test else {}),
                'developerInstructions':('只回复连接测试成功。不要使用任何工具。' if self.test else
                   '这是圆屏转写的语音。简短中文回复。重要指令有歧义时先询问。不得自行批准权限。')
            })
            self.thread = result['thread']['id']
        args = {'threadId':self.thread,'clientUserMessageId':str(uuid.uuid4()),
                'input':[{'type':'text','text':text,'text_elements':[]}]}
        if self.turn and self.panel.phase in (WORK, WAIT):
            await server.call('turn/steer',dict(args,expectedTurnId=self.turn))
            return
        self.ended.clear()
        self.finished = 0
        self.result = ''
        result = await server.call('turn/start',args)
        turn = result['turn']
        if self.turn != turn['id']:
            self.started(turn)

    def started(self, turn):
        if self.turn == turn['id']: return
        self.turn = turn['id']
        self.panel = Panel(task=task_number(self.turn), phase=WORK, detail='语音 · 处理中',
                           started=turn.get('startedAt') or time.time())
        self.update()

    def event(self, method, p):
        if not self.thread or p.get('threadId') != self.thread: return
        if method == 'turn/started':
            self.started(p['turn'])
            return
        if not self.turn or self.ended.is_set() or p.get('turnId',self.turn) != self.turn: return
        panel = self.panel
        if method in ('buddy/wait','buddy/continue'):
            panel.phase=WAIT if method=='buddy/wait' else WORK
            panel.detail='请查看 Mac' if panel.phase==WAIT else '语音 · 处理中'
        elif method == 'turn/completed':
            turn = p['turn']
            if turn['id'] != self.turn: return
            panel.phase = END.get(turn.get('status'),FAILED)
            panel.detail = '语音 · 查看 Mac' if panel.phase == DONE else '语音 · 请查看 Mac'
            self.finished = time.monotonic()
            self.ended.set()
        elif method == 'turn/plan/updated':
            steps = p.get('plan') or []
            panel.total = min(len(steps),65535)
            panel.done = min(sum(x.get('status')=='completed' for x in steps),panel.total)
            panel.detail = '语音 · 执行计划'
        elif method in ('item/started','item/completed'):
            item = p.get('item',{})
            if method == 'item/started':
                panel.detail = '语音 · '+stage(item.get('type'))
            elif item.get('type') == 'agentMessage':
                self.result = clean(item.get('text',''))
                print('Codex  '+self.result)
            else: return
        elif method == 'thread/status/changed':
            status = p.get('status',{})
            if status.get('type') != 'active':return
            panel.phase = WAIT if status.get('activeFlags') else WORK
            panel.detail = '请查看 Mac' if panel.phase == WAIT else '语音 · 处理中'
        else: return
        self.update()


class TargetUnavailable(Exception):
    """No eligible local chat for this recording. Never redirect its text."""


class DesktopRoute:
    """Read only the active owner's last main-window route, without scanning history."""
    def __init__(self):
        home = Path(os.environ.get('CODEX_HOME', Path.home()/'.codex'))
        self.path = (home/'.codex-global-state.sqlite').resolve()
        self.wal = self.path.with_name(self.path.name+'-wal')
        self.version = self.cached = None

    def read(self):
        # One short read transaction keeps the owner and route in the same snapshot.
        # Never wait behind desktop writes on the audio path.
        def setting(db, scope, key):
            row = db.execute('SELECT value FROM settings WHERE scope=? AND key=?',
                             (scope, key)).fetchone()
            return json.loads(row[0]) if row else None

        try:
            with contextlib.closing(sqlite3.connect(self.path.as_uri()+'?mode=ro',
                                                   uri=True, timeout=0)) as db:
                db.execute('BEGIN')
                owner = setting(db, 'global', 'electron-renderer-content-owner')
                if not isinstance(owner, str) or not owner:
                    return None
                page = setting(db, 'electron-owner-atoms:'+owner, 'desktop-last-route-v1')
            route = page.get('route') if isinstance(page, dict) else None
            if isinstance(route, str) and route.startswith('/local/'):
                thread = str(uuid.UUID(route[7:]))
                if route == '/local/'+thread:
                    return thread
        except (ValueError, TypeError, RecursionError):
            pass
        return None

    def poll(self):
        def stamp(path):
            try:
                info = path.stat()
                return info.st_ino, info.st_mtime_ns, info.st_size
            except FileNotFoundError:
                return None

        version = stamp(self.path), stamp(self.wal)
        if version != self.version:
            self.cached = self.read() if version[0] else None
            self.version = version
        return self.cached

    def matches(self, thread):
        try:
            return bool(thread) and self.read() == thread
        except (sqlite3.Error, OSError):
            return False


async def local_thread(server, thread):
    """Find a specific local chat without using recency to infer the selection."""
    page = await server.call('thread/list', {'currentAccountOnly': True, 'archived': False,
        'includedThreadIds': [thread], 'limit': 1, 'useStateDbOnly': True,
        'sourceKinds': ['vscode', 'cli']})
    rows = page.get('data', [])
    if len(rows) != 1 or rows[0].get('id') != thread or not rows[0].get('cwd'):
        raise TargetUnavailable
    item = rows[0]
    workspace = Path(item['cwd']).resolve()
    if not workspace.is_dir() or workspace in (Path('/'), Path.home()):
        raise TargetUnavailable
    return workspace, item


BLOCK = 64 * 1024
EVENT_KINDS = (b'"task_started"', b'"task_complete"', b'"turn_aborted"',
               b'"task_failed"', b'"item_completed"')


def is_activity(line):
    return b'"event_msg"' in line[:160] and any(k in line[:260] for k in EVENT_KINDS)


def activity(line):
    """Keep only lifecycle metadata, never the message or tool result."""
    try:
        obj = json.loads(line)
        if obj.get('type') != 'event_msg':
            return None
        p = obj['payload']
        return dict(type=p.get('type'), turn_id=p.get('turn_id'), started_at=p.get('started_at'),
                    completed_at=p.get('completed_at'), item={'type':(p.get('item') or {}).get('type')})
    except (ValueError, AttributeError, KeyError, TypeError):
        return None


def latest_start(f, end):
    """Search backwards in bounded blocks. A line crossing a block belongs to its start."""
    while end:
        start = max(0, end - BLOCK)
        base = max(0, start - 1)
        f.seek(base)
        block = f.read(end - base + 260)
        limit = len(block)
        while (i := block.rfind(b'"task_started"', 0, limit)) >= 0:
            limit = i
            offset = block.rfind(b'\n', max(0, i - 260), i) + 1
            if (not offset and (base or i >= 260)) or not start <= base + offset < end:
                continue
            f.seek(base + offset)
            line = f.readline(BLOCK)
            if line.endswith(b'\n'):
                event = activity(line)
                if event and event['type'] == 'task_started' and event['turn_id']:
                    return base + offset
        end = start
    return 0


def read_activity(path, inode, pos, partial):
    """Read a fixed snapshot. Skip large unrelated rows even while they are being appended."""
    events = []
    with path.open('rb') as f:
        info = os.fstat(f.fileno())
        reset = inode != info.st_ino or info.st_size < pos
        if reset:
            pos, partial = latest_start(f, info.st_size), b''
        if partial is not None:
            partial = bytearray(partial)
        f.seek(pos)
        while pos < info.st_size:
            chunk = f.readline(min(BLOCK, info.st_size - pos))
            if not chunk:
                break
            pos += len(chunk)
            if partial is not None:
                partial.extend(chunk)
                if (len(partial) >= 260 and not is_activity(partial)) or (
                        len(partial) > 4 * BLOCK and b'"item_completed"' in partial[:260]):
                    # Oversized item details are optional. Never skip a task's final state.
                    partial = None
            if chunk.endswith(b'\n'):
                if partial and is_activity(partial) and (event := activity(partial)):
                    events.append(event)
                partial = bytearray()
    return info.st_ino, pos, bytes(partial) if partial is not None else None, reset, events


class Desktop:
    """Follow lifecycle metadata for the selected local workspace, never copy message text."""
    def __init__(self, workspace, pinned=None):
        self.workspace, self.pinned = workspace, pinned
        self.reset()
        self.panel = Panel(detail='等待新任务')

    def candidate(self,t):
        if t.get('source') not in ('cli','vscode') or t.get('canAcceptDirectInput') is False:return
        if t.get('parentThreadId') or t.get('attachedToThreadId') or t.get('ephemeral') or t.get('archived'):return
        if not t.get('cwd') or Path(t['cwd']).resolve()!=self.workspace:return
        root = (Path(os.environ.get('CODEX_HOME', Path.home()/'.codex'))/'sessions').resolve()
        path = Path(t.get('path') or '').resolve()
        if not path.is_relative_to(root) or not path.name.endswith(t['id']+'.jsonl') or not path.is_file():return
        return t['id'],path,clean(t.get('name') or '').replace('\n',' ')

    async def candidates(self,server,thread=None,exclude=None):
        params = {'cwd':str(self.workspace),'currentAccountOnly':True,'useStateDbOnly':True,
                  'archived':False,'limit':30,'sortKey':'updated_at','sourceKinds':['vscode','cli']}
        if thread: params.update(includedThreadIds=[thread],limit=1)
        if exclude: params['excludedThreadIds'] = [exclude]
        matches=[]
        while True:
            result=await server.call('thread/list',params)
            for t in result.get('data',[]):
                if t['id']==exclude or (thread and t['id']!=thread):continue
                if match:=self.candidate(t):matches.append(match)
            cursor=result.get('nextCursor')
            if thread or len(matches)>=2 or not cursor:break
            if cursor==params.get('cursor'):raise RuntimeError('对话列表未更新')
            params=dict(params,cursor=cursor)
        return matches

    def reset(self,thread=None,path=None):
        self.thread,self.path,self.pos,self.inode=thread,path,0,None
        self.partial=b''
        self.validated=True
        self.ambiguous=False
        self.panel=Panel(detail='等待新任务' if thread else '请在 Mac 打开对话')
        self.turn=''
        self.finished=0

    async def select(self,server,exclude=None):
        pinned=self.pinned
        matches=await self.candidates(server,pinned,exclude)
        if pinned!=self.pinned:return
        if not matches:
            self.reset()
            return
        # Most recently updated does not imply foreground. It is OK for
        # read-only progress, but not enough to send a voice instruction.
        ambiguous=not self.pinned and len(matches)>1
        thread,path,title=matches[0]
        if (thread,path)!=(self.thread,self.path):
            self.reset(thread,path)
            print('跟随对话',title[:60],thread)
        if ambiguous and not self.ambiguous:
            print('此项目有多条对话。请在目标 Codex 对话里运行“绑定当前对话.command”。')
        self.ambiguous=ambiguous
        self.validated=True

    @property
    def voice_target(self):
        return None if self.ambiguous or not self.validated else self.thread

    async def enqueue(self,server,target,text,connected):
        # Capture at the first audio packet, then re-check account, project and
        # thread immediately before sending. Never reselect "latest" here.
        if not target or (self.pinned and target!=self.pinned) or not self.workspace.is_dir():
            raise TargetUnavailable
        matches=await self.candidates(server,self.pinned)
        if len(matches)!=1 or matches[0][0]!=target or not connected():
            raise TargetUnavailable
        message_id=str(uuid.uuid4())
        result=await server.call('thread/queue/add',{
            'threadId':target,'clientUserMessageId':message_id,
            'input':[{'type':'text','text':text,'text_elements':[]}],
        })
        receipt=result['queuedSubmission']
        if not receipt.get('id') or receipt.get('clientUserMessageId')!=message_id:
            raise RuntimeError('无法确认语音回执')
        print('语音已入队',target,'请保持目标对话打开，忙时等待当前任务结束。')

    def apply(self,event):
        kind,turn=event.get('type'),event.get('turn_id')
        if kind == 'task_started' and turn:
            self.turn = turn
            self.panel = Panel(phase=WORK,task=task_number(turn),
                               started=event.get('started_at') or time.time(),detail='桌面 · 处理中')
        elif self.turn and self.turn==turn and self.panel.phase==WORK:
            if kind in ('task_complete','turn_aborted','task_failed'):
                phase={'task_complete':DONE,'turn_aborted':STOP,'task_failed':FAILED}[kind]
                self.panel.phase = phase
                self.finished = event.get('completed_at') or time.time()
                self.panel.detail = '桌面 · 查看 Mac'
            elif kind=='item_completed':
                self.panel.detail='桌面 · '+stage((event.get('item') or {}).get('type'))

    def pending_read(self):
        if self.path and self.validated:
            info=self.path.stat()
            if self.inode!=info.st_ino or info.st_size!=self.pos:
                return self.path,self.inode,self.pos,self.partial

    def accept(self,result):
        self.inode,self.pos,self.partial,reset,events=result
        if reset:
            self.panel=Panel(detail='等待新任务')
            self.turn=''
            self.finished=0
        for event in events:self.apply(event)

    def poll(self):
        if args:=self.pending_read():
            self.accept(read_activity(*args))

    async def poll_async(self):
        if args:=self.pending_read():
            result=await asyncio.to_thread(read_activity,*args)
            if self.validated and args[:3]==(self.path,self.inode,self.pos):
                self.accept(result)

    def current(self):
        if not self.validated:return Panel(detail='等待新任务')
        if self.panel.phase in (DONE,STOP,FAILED) and time.time()-self.finished>25:
            return Panel(detail='等待新任务')
        return self.panel
