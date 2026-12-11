// 입력 소스를 ABC(영문)로 바꾼다. nvim에서 삽입 모드를 나갈 때 부른다.
import Carbon
let want = "com.apple.keylayout.ABC"
let props = [kTISPropertyInputSourceID as String: want] as CFDictionary
if let list = TISCreateInputSourceList(props, false)?.takeRetainedValue() as? [TISInputSource],
   let src = list.first {
    TISSelectInputSource(src)
}
