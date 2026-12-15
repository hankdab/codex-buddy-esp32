// A single, local decision. Default, escape, timeout and all errors deny.
import AppKit
let bytes=FileHandle.standardInput.readDataToEndOfFile()
guard let message=String(data:bytes,encoding:.utf8),!message.isEmpty else {exit(1)}
let app=NSApplication.shared
app.setActivationPolicy(.accessory)
let alert=NSAlert()
alert.messageText="圆屏语音任务请求授权"
alert.informativeText="请核对下面的操作。允许仅对本次请求生效。"
alert.alertStyle = .warning
alert.addButton(withTitle:"拒绝").keyEquivalent="\r"
alert.addButton(withTitle:"允许一次")
let scroll=NSScrollView(frame:NSRect(x:0,y:0,width:480,height:225))
scroll.hasVerticalScroller=true
let text=NSTextView(frame:scroll.bounds)
text.autoresizingMask=[.width]
text.isVerticallyResizable=true
text.isEditable=false
text.isSelectable=true
text.font = .monospacedSystemFont(ofSize:13,weight:.regular)
text.string=message
scroll.documentView=text
alert.accessoryView=scroll
app.activate(ignoringOtherApps:true)
if alert.runModal() == .alertSecondButtonReturn {print("once")}
else {print("decline")}
