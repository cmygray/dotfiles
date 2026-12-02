-- * 영문만 자동으로 바꾼다. 한글 입력기를 코드로 고르면 보고값과 실제 입력이 어긋나는 문제가
--   있어서, 한글은 자동 전환하지 않는다(우⌥ 탭으로 직접 바꾼다).
-- * 이미 영문이면 아무것도 하지 않는다(테두리 갱신·macOS 툴팁 같은 부수 효과 방지).
-- * 앱 활성화 알림이 올 때만 실행되므로 평소 비용은 없다.

local M = {}

local ABC = "com.apple.keylayout.ABC"

M.english_apps = {
    ["com.superlogical.rex"] = true,
    ["com.citrolabs.ego.lite"] = true, -- ego lite
    ["dev.serafim.fast"] = true,       -- yab
    ["com.mitchellh.ghostty"] = true,
}

M.watcher = hs.application.watcher.new(function(_, event, app)
    if event ~= hs.application.watcher.activated or not app then return end
    if not M.english_apps[app:bundleID() or ""] then return end
    if hs.keycodes.currentSourceID() ~= ABC then
        hs.keycodes.currentSourceID(ABC)
    end
end):start()

return M
