-- 입력소스 표시
--   * 한글일 때: 모든 화면 가장자리에 강조색 유리 테두리(바깥은 진하고 안쪽으로 투명해지는 띠 + 하이라이트 선)
--   * 전환 순간(기본 꺼짐): 포커스 화면 아래쪽에 '한' / 'A' HUD를 잠깐 띄움
-- 전환 키 자체는 Karabiner(karabiner/karabiner.json의 '입력소스:' 규칙)가 처리한다.

local M = {}

local KOREAN_PATTERN = "^com%.apple%.inputmethod%.Korean"
local LEVEL = hs.canvas.windowLevels.overlay
local BEHAVIOR = { "canJoinAllSpaces", "stationary", "fullScreenAuxiliary" }

M.config = {
    border = true,
    hud = false, -- 전환 순간 표시는 macOS 기본 툴팁에 맡김
    color = nil,         -- nil이면 macOS 강조 색상(시스템 설정 > 화면 모드 > 강조 색상)을 따름
    band_width = 27,     -- 가장자리에서 안쪽으로 투명해지는 띠 두께(px)
    edge_alpha = 0.55,   -- 가장자리 쪽 띠 불투명도 (유리처럼 반투명하게)
    rim_width = 1,       -- 가장 바깥 하이라이트 선 두께(px)
    rim_alpha = 0.7,
    corner_radius = 16,  -- macOS 창 모서리 반경(pt). 띠 안쪽 선은 같은 중심을 공유하도록 1px씩 줄어든다
    hud_size = 72,
    hud_text_size = 36,
    hud_bottom_offset = 160, -- 화면 아래에서 HUD까지 거리
    hud_hold = 0.35,     -- 초
    hud_fade = 0.2,      -- 초
}

local borders = {}
local hud, hud_timer
local last_korean

local function is_korean()
    return (hs.keycodes.currentSourceID() or ""):match(KOREAN_PATTERN) ~= nil
end

local function key_color()
    if M.config.color then return M.config.color end
    local c = hs.drawing.color.lists().System.controlAccentColor
    return { red = c.red, green = c.green, blue = c.blue }
end

local function with_alpha(c, a)
    return { red = c.red, green = c.green, blue = c.blue, alpha = a }
end

-- 강조색을 흰색 쪽으로 섞어 유리 가장자리의 반사광처럼 보이게 한다
local function rim_color(c, a)
    local mix = function(v) return v + (1 - v) * 0.6 end
    return { red = mix(c.red), green = mix(c.green), blue = mix(c.blue), alpha = a }
end

-- 바깥에서 k번째(0부터) 1px 둥근 선. 바깥은 진하고 안쪽으로 갈수록 투명(ease-out)
-- rect: 띠의 바깥 경계(canvas 로컬 좌표). 맞닿은 모니터 쪽은 화면 밖까지 늘려 잘리게 한다
local function ring(rect, k, base)
    local cfg = M.config
    local color
    if k < cfg.rim_width then
        color = rim_color(base, cfg.rim_alpha)
    else
        local t = (k - cfg.rim_width) / (cfg.band_width - cfg.rim_width)
        color = with_alpha(base, cfg.edge_alpha * (1 - t) ^ 2)
    end
    local inset = k + 0.5 -- 1px 선의 중심
    local radius = math.max(cfg.corner_radius - inset, 0)
    return {
        type = "rectangle", action = "stroke", strokeWidth = 1, strokeColor = color,
        frame = { x = rect.x + inset, y = rect.y + inset, w = rect.w - 2 * inset, h = rect.h - 2 * inset },
        roundedRectRadii = { xRadius = radius, yRadius = radius },
    }
end

-- frames[i]의 한 변에서 다른 모니터와 맞닿지 않은 구간들을 canvas 로컬 좌표 {시작, 끝}으로 돌려준다
local function uncovered(frames, i, side)
    local f = frames[i]
    local horizontal = side == "top" or side == "bottom"
    local lo, hi = 0, horizontal and f.w or f.h
    local covered = {}
    for j, n in ipairs(frames) do
        if j ~= i then
            local touches =
                (side == "top" and n.y + n.h == f.y) or
                (side == "bottom" and n.y == f.y + f.h) or
                (side == "left" and n.x + n.w == f.x) or
                (side == "right" and n.x == f.x + f.w)
            if touches then
                local a = horizontal and (n.x - f.x) or (n.y - f.y)
                local z = a + (horizontal and n.w or n.h)
                a, z = math.max(a, lo), math.min(z, hi)
                if a < z then table.insert(covered, { a, z }) end
            end
        end
    end
    table.sort(covered, function(p, q) return p[1] < q[1] end)
    local out, cur = {}, lo
    for _, s in ipairs(covered) do
        if s[1] > cur then table.insert(out, { cur, s[1] }) end
        cur = math.max(cur, s[2])
    end
    if cur < hi then table.insert(out, { cur, hi }) end
    return out
end

local function build_borders()
    for _, c in ipairs(borders) do c:delete() end
    borders = {}
    if not M.config.border then return end

    local cfg = M.config
    local base = key_color()
    local frames = {}
    for _, scr in ipairs(hs.screen.allScreens()) do table.insert(frames, scr:fullFrame()) end

    for i, f in ipairs(frames) do
        local c = hs.canvas.new(f)
        c:level(LEVEL)
        c:behaviorAsLabels(BEHAVIOR)

        -- 다른 모니터와 완전히 맞닿은 변은 둥근 사각형을 화면 밖으로 밀어내 변과 모서리를 함께 잘라낸다.
        -- (일부만 맞닿은 변은 그대로 그린다)
        local push = cfg.corner_radius + cfg.band_width + 2
        local hidden = function(side) return #uncovered(frames, i, side) == 0 end
        local x0 = hidden("left") and -push or 0
        local y0 = hidden("top") and -push or 0
        local x1 = f.w + (hidden("right") and push or 0)
        local y1 = f.h + (hidden("bottom") and push or 0)
        local rect = { x = x0, y = y0, w = x1 - x0, h = y1 - y0 }

        for k = 0, cfg.band_width - 1 do c:appendElements(ring(rect, k, base)) end
        table.insert(borders, c)
    end
    M.borders = borders
end

local function set_borders(visible)
    for _, c in ipairs(borders) do
        if visible then c:show() else c:hide() end
    end
end

local function show_hud(korean)
    if not M.config.hud then return end
    local cfg = M.config

    if hud_timer then hud_timer:stop() end
    if hud then hud:delete() end

    local f = hs.screen.mainScreen():frame()
    local s = cfg.hud_size
    local line_h = cfg.hud_text_size * 1.25
    hud = hs.canvas.new({ x = f.x + (f.w - s) / 2, y = f.y + f.h - s - cfg.hud_bottom_offset, w = s, h = s })
    hud:level(LEVEL)
    hud:behaviorAsLabels(BEHAVIOR)
    hud[1] = {
        type = "rectangle",
        action = "fill",
        fillColor = { white = 0.08, alpha = 0.78 },
        roundedRectRadii = { xRadius = 16, yRadius = 16 },
    }
    hud[2] = {
        type = "text",
        text = korean and "한" or "A",
        textSize = cfg.hud_text_size,
        textAlignment = "center",
        textColor = korean and cfg.color or { white = 0.95, alpha = 1 },
        frame = { x = 0, y = (s - line_h) / 2, w = s, h = line_h },
    }
    hud:show()

    local current = hud
    hud_timer = hs.timer.doAfter(cfg.hud_hold, function()
        if hud == current then
            hud = nil
            current:delete(cfg.hud_fade)
        end
    end)
end

local function apply(with_hud)
    local korean = is_korean()
    if korean == last_korean then return end -- 같은 상태로 중복 이벤트가 와도 무시
    last_korean = korean
    set_borders(korean)
    if with_hud then show_hud(korean) end
end

hs.keycodes.inputSourceChanged(function() apply(true) end)

local function rebuild()
    build_borders()
    last_korean = nil
    apply(false)
end

M.screen_watcher = hs.screen.watcher.new(rebuild):start()

-- 강조 색상·다크 모드가 바뀌면 테두리 색을 다시 만든다
M.color_watchers = {}
for _, name in ipairs({ "AppleColorPreferencesChangedNotification", "AppleInterfaceThemeChangedNotification" }) do
    table.insert(M.color_watchers, hs.distributednotifications.new(function()
        M.rebuild_timer = hs.timer.doAfter(0.3, rebuild) -- 설정값이 반영될 시간을 조금 주고, GC되지 않게 붙잡아 둔다
    end, name):start())
end

-- 입력소스를 바꾸지 않고 모양만 확인할 때: hs -c "package.loaded[\"modules.inputsource_aurora\"].preview(true)"
M.preview = set_borders

build_borders()
apply(false)

return M
