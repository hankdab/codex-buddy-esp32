// Read only Weather's visible descriptions. No AX actions, screenshots or location requests.
import Cocoa

func field(_ e: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    guard AXUIElementCopyAttributeValue(e,key as CFString,&value) == .success else {return nil}
    return value
}
func string(_ e: AXUIElement, _ key: String) -> String { field(e,key) as? String ?? "" }
func children(_ e: AXUIElement) -> [AXUIElement] {field(e,"AXChildren") as? [AXUIElement] ?? []}
func root(_ app:NSRunningApplication) -> AXUIElement {
    let a=AXUIElementCreateApplication(app.processIdentifier)
    AXUIElementSetMessagingTimeout(a,0.5)
    return a
}
func menuValue() -> String {
    guard let menu=NSRunningApplication.runningApplications(withBundleIdentifier:"com.apple.weather.menu").first,
          let bar=field(root(menu),"AXExtrasMenuBar"), CFGetTypeID(bar)==AXUIElementGetTypeID() else {return ""}
    for item in children(bar as! AXUIElement) where string(item,"AXRole")=="AXMenuBarItem" {
        let value=string(item,"AXValue")
        if !value.isEmpty {return value}
    }
    return ""
}

struct Reading: Encodable {
    var menu="", sidebar="", current="", wind=""
}
func sample() -> Reading {
    var r=Reading(menu:menuValue())
    guard let app=NSRunningApplication.runningApplications(withBundleIdentifier:"com.apple.weather").first,
          let windows=field(root(app),"AXWindows") as? [AXUIElement],
          let w=windows.first(where:{string($0,"AXIdentifier")=="SceneWindow"}) else {return r}
    let selected=string(w,"AXTitle")
    var count=0, first="", now="", wind="", summary=""
    func visit(_ e:AXUIElement, _ depth:Int, _ sidebar:Bool) {
        if depth>16 || count>155 || (sidebar && !first.isEmpty) {return}
        count+=1
        let label=string(e,"AXDescription"), role=string(e,"AXRole")
        let list=sidebar || ["位置列表","Location List","Locations","位置清單"].contains(label)
        if list && role=="AXButton" && !label.isEmpty {first=label;return}
        if role=="AXButton" {
            if ["现在","目前","現在","Now"].contains(label) {now=string(e,"AXValue")}
            if ["风、","風、","Wind,","Wind:"].contains(where:label.hasPrefix) {wind=label}
        }
        if role=="AXGenericElement" && !selected.isEmpty && label.hasPrefix(selected+",") && summary.isEmpty {
            summary=label
        }
        if role=="AXGroup" || role=="AXWindow" || role=="AXScrollArea" || role=="AXList" {
            for el in children(e) {visit(el,depth+1,list)}
        }
    }
    visit(w,0,false)
    let parts=first.components(separatedBy:CharacterSet(charactersIn:"、,")).map{$0.trimmingCharacters(in:.whitespaces)}
    // Do not use weather from a different city the user is inspecting.
    if let temp=parts.firstIndex(where:{$0.contains("°")}), temp+1<parts.count {
        r.sidebar=parts[temp+1]
    }
    if !selected.isEmpty && parts.prefix(2).contains(selected) {
        r.wind=wind
        if !now.isEmpty {r.current=now}
        else {
            let fields=summary.components(separatedBy:",")
            if fields.count>=4 {r.current=fields[2]}
        }
    }
    return r
}
guard AXIsProcessTrusted() else {exit(3)}
let start=CommandLine.arguments.contains("--start")
if start && NSRunningApplication.runningApplications(withBundleIdentifier:"com.apple.weather").isEmpty {
    let config=NSWorkspace.OpenConfiguration()
    config.activates=false
    config.hides=true
    NSWorkspace.shared.openApplication(at:URL(fileURLWithPath:"/System/Applications/Weather.app"),configuration:config){_,_ in}
}
var value=sample()
if start {
    for _ in 0..<12 where value.current.isEmpty {
        RunLoop.main.run(until:Date(timeIntervalSinceNow:0.5))
        value=sample()
    }
}
FileHandle.standardOutput.write(try JSONEncoder().encode(value))
