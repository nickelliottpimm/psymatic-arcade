-- CRT TV aspect rule (loaded by crt_player.py).
--
-- The tube is 4:3 but is fed a 16:9 picture that the modulator squeezes back, so
-- every picture must fill the whole 16:9 output:
--   * 4:3 files:  stretch to fill (the player runs with keepaspect=no).
--   * wider files (16:9 and up): cut away the sides to leave the centre 4:3 area,
--     then stretch that to fill. The sides are lost on purpose.
-- "Wider" means display aspect above WIDE_ABOVE. 4:3 is 1.33 and 16:9 is 1.78, so
-- 1.55 sits in the gap.

local WIDE_ABOVE = 1.55
local TARGET = 4 / 3

local function crop_for(p)
  local w, h, dar = p.w, p.h, p.aspect
  if not (w and h and dar and dar > 0) then return nil end
  if dar <= WIDE_ABOVE then return w, h, 0, 0 end
  local cw = math.floor(w * TARGET / dar / 2 + 0.5) * 2   -- even width
  if cw > w then cw = w end
  return cw, h, math.floor((w - cw) / 2 / 2 + 0.5) * 2, 0
end

local have_video_crop = mp.get_property("video-crop") ~= nil   -- mpv 0.38 and newer

local function apply(_, p)
  if not p then return end
  local cw, ch, x, y = crop_for(p)
  if not cw then return end
  if have_video_crop then
    mp.set_property("video-crop", string.format("%dx%d+%d+%d", cw, ch, x, y))
  else  -- older mpv: software crop filter
    mp.commandv("vf", "set", string.format("lavfi=[crop=%d:%d:%d:%d]", cw, ch, x, y))
  end
end

mp.observe_property("video-params", "native", apply)
