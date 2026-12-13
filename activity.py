import json
import math
import os
from datetime import date, timedelta
from functools import lru_cache
from urllib.request import Request, urlopen

from PIL import Image, ImageDraw, ImageFilter, ImageFont


CANVAS_SIZE = (1080, 382)
SPRITE_SIZE = (56, 28)
PIXEL_SCALE = 3
FRAME_COUNT = 120
FRAME_DURATION_MS = 80

SIT_START = 0.39
SIT_END = 0.69
SLEEP_START = 0.43
SLEEP_END = 0.65
JUMP_STARTS = (0.13, 0.29, 0.74)
JUMP_DURATION = 0.10
JUMP_HEIGHT = 38

CALENDAR_QUERY = """
query Calendar($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""


def fetch_calendar(login: str, token: str) -> tuple[int, dict[date, int]]:
    payload = {"query": CALENDAR_QUERY, "variables": {"login": login}}
    request = Request(
        "https://api.github.com/graphql",
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    with urlopen(request, timeout=30) as response:
        result = json.load(response)

    if result.get("errors"):
        raise RuntimeError(result["errors"])

    user = result["data"]["user"]
    if not user:
        raise ValueError(f"GitHub user not found: {login}")

    calendar = user["contributionsCollection"]["contributionCalendar"]
    counts = {}
    for week in calendar["weeks"]:
        for day in week["contributionDays"]:
            counts[date.fromisoformat(day["date"])] = day["contributionCount"]

    if not counts:
        raise ValueError("GitHub returned an empty calendar")

    return calendar["totalContributions"], counts


@lru_cache(maxsize=8)
def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype("DejaVuSansMono.ttf", size)


def draw_statistics(draw, total, active_days, end_date):
    fields = (
        (35, "CONTRIBUTIONS", total, 25),
        (410, "ACTIVE DAYS", active_days, 25),
        (766, "PAST 12 MONTHS", end_date.isoformat(), 18),
    )
    for x, label, value, size in fields:
        draw.text((x, 328), str(value), font=font(size), fill=235, anchor="lm")
        draw.text((x, 356), label, font=font(15), fill=154, anchor="lm")

    for x in (365, 718):
        draw.line((x, 315, x, 362), fill=46)


def cell_brightness(count: int, peak: int) -> int:
    if count == 0:
        return 35
    return 135 + round(115 * math.sqrt(count / peak))


def draw_calendar(draw, counts, end_date):
    first_day = min(counts)
    first_sunday = first_day - timedelta(days=(first_day.weekday() + 1) % 7)
    weeks = (end_date - first_sunday).days // 7 + 1
    column_width = 19 if weeks <= 53 else 18
    left = (CANVAS_SIZE[0] - weeks * column_width) // 2 + 2
    peak = max(counts.values())

    for day, count in counts.items():
        column, row = divmod((day - first_sunday).days, 7)
        x = left + column * column_width
        y = 123 + row * 19
        shade = cell_brightness(count, peak)
        draw.rounded_rectangle((x, y, x + 14, y + 14), radius=3, fill=shade)

        first_sunday_of_month = row == 0 and day.day <= 7
        if first_sunday_of_month and column < weeks - 1:
            draw.text((x, 262), day.strftime("%b"), font=font(14), fill=146)


def build_background(total: int, counts: dict[date, int]) -> Image.Image:
    background = Image.new("L", CANVAS_SIZE, 4)
    draw = ImageDraw.Draw(background)
    end_date = max(counts)
    active_days = sum(count > 0 for count in counts.values())
    draw_statistics(draw, total, active_days, end_date)
    draw_calendar(draw, counts, end_date)
    return background


def draw_sitting_body(draw, tail_swing):
    draw.ellipse((13, 11, 34, 24), fill=255)
    draw.rectangle((15, 18, 35, 24), fill=255)
    tail = [(19, 22), (11, 23), (6, 21), (5, 18 + tail_swing)]
    draw.line(tail, fill=255, width=4)


def draw_legs(draw, step):
    paw_offsets = ((-3, 0), (0, 0), (3, 0), (0, -2))
    for hip_x, phase in ((17, 0), (21, 2), (30, 2), (34, 0)):
        dx, dy = paw_offsets[(step + phase) % 4]
        paw_x, paw_y = hip_x + dx, 24 + dy
        draw.line((hip_x, 18, paw_x, paw_y), fill=255, width=3)
        draw.line((paw_x, paw_y, paw_x + 2, paw_y), fill=255, width=2)


def draw_walking_body(draw, step, rise, tail_swing):
    draw.rounded_rectangle((13, 12 - rise, 36, 21 - rise), radius=4, fill=255)
    draw_legs(draw, step)
    tail = [(16, 16), (10, 14), (7, 8), (4 + tail_swing, 6), (2 + tail_swing, 8)]
    draw.line(tail, fill=255, width=3)


def draw_head(draw, x, y):
    draw.rounded_rectangle((x, y + 3, x + 15, y + 14), radius=4, fill=255)
    left_ear = [(x, y + 6), (x, y), (x + 3, y + 2), (x + 5, y + 5)]
    right_ear = [(x + 10, y + 5), (x + 15, y), (x + 15, y + 6)]
    draw.polygon(left_ear, fill=255)
    draw.polygon(right_ear, fill=255)


def draw_face(draw, x, y, sleeping):
    for eye_x in (x + 4, x + 11):
        if sleeping:
            draw.line((eye_x - 1, y + 9, eye_x + 1, y + 9), fill=245)
        else:
            draw.rectangle((eye_x, y + 7, eye_x + 1, y + 9), fill=255)
    draw.point((x + 8, y + 11), fill=226)


def draw_sleep_marks(sprite, mask, progress):
    bob = round(math.sin(progress * math.pi * 24))
    for x, y in ((40, 8 + bob), (47, 3 + bob)):
        points = [(x, y), (x + 3, y), (x, y + 3), (x + 3, y + 3)]
        for layer in (sprite, mask):
            ImageDraw.Draw(layer).line(points, fill=255)


def cat_sprite(progress: float) -> tuple[Image.Image, Image.Image]:
    silhouette = Image.new("L", SPRITE_SIZE)
    draw = ImageDraw.Draw(silhouette)
    sleeping = SLEEP_START < progress < SLEEP_END
    tail_swing = round(2 * math.sin(12 * math.pi * progress))

    if SIT_START < progress < SIT_END:
        draw_sitting_body(draw, tail_swing)
        head_x, head_y = 22, 10 if sleeping else 5
    else:
        step = round(80 * progress) % 4
        rise = step % 2
        draw_walking_body(draw, step, rise, tail_swing)
        head_x, head_y = 26, 5 - rise

    draw_head(draw, head_x, head_y)
    mask = silhouette.filter(ImageFilter.MaxFilter(3))
    sprite = Image.new("L", SPRITE_SIZE, 206)
    sprite.paste(6, mask=silhouette)
    draw_face(ImageDraw.Draw(sprite), head_x, head_y, sleeping)
    if sleeping:
        draw_sleep_marks(sprite, mask, progress)

    size = tuple(side * PIXEL_SCALE for side in SPRITE_SIZE)
    return (
        sprite.resize(size, Image.Resampling.NEAREST),
        mask.resize(size, Image.Resampling.NEAREST),
    )


def cat_position(progress: float) -> tuple[int, int]:
    start_x, rest_x, end_x = -156, 660, 1110
    if progress < SIT_START:
        x = start_x + (rest_x - start_x) * (progress / SIT_START)
    elif progress > SIT_END:
        fraction = (progress - SIT_END) / (1 - SIT_END)
        x = rest_x + (end_x - rest_x) * fraction
    else:
        x = rest_x

    ground_y = 44
    for start in JUMP_STARTS:
        if start < progress < start + JUMP_DURATION:
            angle = math.pi * (progress - start) / JUMP_DURATION
            return round(x), ground_y - round(JUMP_HEIGHT * math.sin(angle))

    return round(x), ground_y


def render_frame(background: Image.Image, progress: float) -> Image.Image:
    frame = background.copy()
    sprite, mask = cat_sprite(progress)
    frame.paste(sprite, cat_position(progress), mask)
    return frame


def save_animation(background: Image.Image, filename: str):
    frames = (render_frame(background, i / FRAME_COUNT) for i in range(FRAME_COUNT))
    first_frame = next(frames)
    first_frame.save(
        filename,
        save_all=True,
        append_images=frames,
        loop=0,
        duration=FRAME_DURATION_MS,
        optimize=True,
    )


def main():
    login = os.environ["GITHUB_REPOSITORY_OWNER"]
    token = os.environ["GH_TOKEN"]
    total, counts = fetch_calendar(login, token)
    background = build_background(total, counts)
    save_animation(background, "activity.gif")


if __name__ == "__main__":
    main()
