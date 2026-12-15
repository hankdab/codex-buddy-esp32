// A dedicated local app so mouse control can be granted and revoked separately.
// Input is only a short-lived pipe created by the paired RoundOS bridge.
import Foundation
import AppKit
import CoreGraphics

let simulate = CommandLine.arguments.contains("--simulate")
var active = false
var sent = 0
var lastClick: TimeInterval = 0
var lastPoint = CGPoint.zero
var lastState = ""
var asked = false
func status(_ value: String) {
    if lastState != value {
        FileHandle.standardOutput.write(Data((value+"\n").utf8))
        lastState = value
    }
}
func permitted() -> Bool { simulate || CGPreflightPostEventAccess() }
func emit(_ event: CGEvent) {
    if !simulate { event.post(tap: .cghidEventTap) }
    sent += 1
}
func target(_ point: CGPoint) -> CGPoint {
    // Clamp distant edges but allow a seamless transition to adjacent displays.
    var count: UInt32 = 0
    var screens = [CGDirectDisplayID](repeating: 0, count: 16)
    guard CGGetActiveDisplayList(UInt32(screens.count),&screens,&count) == .success else {return point}
    var result = point, distance = CGFloat.infinity
    for id in screens.prefix(Int(count)) {
        let r = CGDisplayBounds(id)
        if r.contains(point) {return point}
        let p = CGPoint(x: min(r.maxX-1,max(r.minX,point.x)),y:min(r.maxY-1,max(r.minY,point.y)))
        let d = hypot(p.x-point.x,p.y-point.y)
        if d < distance { distance=d;result=p }
    }
    return result
}
func handle(_ command: String) {
    let words = command.split(separator:" ")
    guard let op=words.first else {return}
    if op == "off" {active=false;lastClick=0;return}
    if op == "on" {
        active=true
        if !permitted() && !asked {
            asked=true
            status("permission")
            _ = CGRequestPostEventAccess()
        }
    }
    if op == "check" || op == "on" {
        status(permitted() ? "ready":"permission")
        return
    }
    guard active,words.count==3,let x=Int(words[1]),let y=Int(words[2]),
          (-175...175).contains(x),(-175...175).contains(y) else {return}
    guard permitted() else {status("permission");return}
    let now=ProcessInfo.processInfo.systemUptime
    if op == "wheel" {
        guard let wheel=CGEvent(scrollWheelEvent2Source:nil,units:.pixel,wheelCount:2,
                                wheel1:Int32(-2*y),wheel2:Int32(-2*x),wheel3:0) else {return}
        emit(wheel)
        return
    }
    guard let current=CGEvent(source:nil)?.location else {return}
    if op=="move" {
        let speed = min(4.2,1.25+0.09*hypot(Double(x),Double(y)))
        let location=target(CGPoint(x:current.x+Double(x)*speed,y:current.y+Double(y)*speed))
        guard let event=CGEvent(mouseEventSource:nil,mouseType:.mouseMoved,
                                mouseCursorPosition:location,mouseButton:.left) else {return}
        event.setIntegerValueField(.mouseEventDeltaX,value:Int64(location.x-current.x))
        event.setIntegerValueField(.mouseEventDeltaY,value:Int64(location.y-current.y))
        emit(event)
    } else if op=="click" && x==0 && y==0 {
        let twice=now-lastClick <= NSEvent.doubleClickInterval && hypot(current.x-lastPoint.x,current.y-lastPoint.y)<5
        guard let down=CGEvent(mouseEventSource:nil,mouseType:.leftMouseDown,mouseCursorPosition:current,mouseButton:.left),
              let up=CGEvent(mouseEventSource:nil,mouseType:.leftMouseUp,mouseCursorPosition:current,mouseButton:.left) else {return}
        for event in [down,up] {
            event.setIntegerValueField(.mouseEventClickState,value:twice ? 2:1)
            emit(event)
        }
        lastClick=twice ? 0:now
        lastPoint=current
    }
}
if !simulate && !CommandLine.arguments.contains("--bridge") {exit(0)}
status(permitted() ? "ready":"permission")
while let line = readLine() {
    if line=="quit" {break}
    autoreleasepool {handle(line)}
}
if simulate {status("simulated "+String(sent))}
