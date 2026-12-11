# TikTok playbook for gaming clips

Read by `clips-thumbnail-creator`, `clip-publisher` and `script-writer`. Written after the first GTA VI batch (2026-11-19) got ~0 views in 48 h.

## Why a post gets 0 views (read this before changing content)
Weak content normally still gets a first test batch of viewers (tens to a few hundred views). **Exactly 0 after 48 h usually means the video was never distributed**, which is an account/policy/visibility problem, not a "bad video" problem. Check in this order, in the TikTok app / TikTok Studio:
1. **Visibility:** every post is `Everyone`, not `Friends`/`Only me`. Posts made through third-party schedulers or unaudited API apps are forced private.
2. **Account check:** TikTok Studio → Account check / Content check for FYF eligibility. A reposted-content flag shows here ("not eligible for For You").
3. **Inbox → System notifications:** policy or copyright notices (Rockstar/Take-Two game footage, streamer music, DMCA).
4. **Account state:** age of the account, number of posts, whether the profile is complete (photo, bio), whether the account is warmed up (watching, liking, following in the gaming niche for a few days).
5. **Views counter bug:** counters can lag 2–24 h. After 48 h, 0 is real.

## What we know is wrong with the first batch (verified in the files)
| Problem | Evidence | Why it hurts |
|---|---|---|
| 12 hashtags, including `#shorts` (YouTube) and `#fyp` | `post.txt` | Noise; TikTok recommends a few relevant tags. `#shorts` tells TikTok the video was made for YouTube. |
| A YouTube link in the caption | `🎥 Streamer on YouTube: https://youtube.com/...` | Links aren't clickable on TikTok, and it sends viewers off-platform. |
| Identical caption/tags on all 3 platforms | one description for all | Cross-posted look; TikTok wants native text. |
| Other creators' footage with almost no change | split layout, their webcam, chat, overlay | TikTok's Integrity & Authenticity rules make unoriginal/reproduced content with no new or creative changes **ineligible for the For You feed** (post stays up, reach is capped). |
| Same moments everyone clips at launch | GTA VI day 1, big streamers | Saturated tag, duplicate-detection risk, a huge number of identical clips. |
| 65–99 s with a slow start | hook text over a static reaction; payoff late | Completion/replay rate is the strongest signal; short and fast wins for cold accounts. |
| Weak visual first frame on 2 of 5 | 480p, tiny video on dark blur bars, original stream chat visible | Low retention in the first second; looks like a re-upload. |
| Several clips are one long take | no cuts, no new context | Nothing "transformative". |

## Rules for every TikTok post
**Caption** (what gets typed in the description box):
- One hook sentence in your own words (≤ 100 characters), 0–1 emoji. Then a short question that invites comments.
- **3–5 hashtags**, no more: 1 game (`#GTA6`), 1 streamer, 1 moment type, 1 broad (`#gaming`). **Never** `#fyp`, `#foryou`, `#shorts`, `#viral`.
- Credit as text: `🎥 Jynxzi` or `via @handle`. **No URLs.**
- Written fresh for TikTok; do not reuse the YouTube/Instagram text.
- No claims the clip can't pay off, no unconfirmed leaks, no AI-fake "gameplay" claims.

**Video:**
- **15–45 s** for accounts under ~1,000 followers (our setting's 65 s ideal is too long for a cold account). Hard cap 60 s until a post gets traction.
- The **payoff or the question in the first 1–2 s**. Start on the action, not on the greeting. Cut dead air.
- Add something of our own: cuts, zoom punches, a one-line context card, or a clear commentary caption. Not a straight cut of someone else's stream.
- 720p source minimum. Remove the streamer's chat and overlays (crop them out) or choose clips without them.
- Use the game's native audio and the stream's commentary; no copyrighted music.

**Cadence:**
- **1–2 posts per day**, spaced 6+ hours apart. Never 5 at once.
- Post when the gaming audience is online (evening local time of the target audience), same slots daily.
- Reply to every comment in the first hour; the pinned comment asks a question.
- Warm up a new account for 3–7 days (watch, like and follow in the niche) before the first post.

**Measure** (each post, at 24 h and 48 h): views, average watch time, completion %, and "For You" share of traffic. Under 50 views at 24 h with traffic from "Following" only = not distributed → go back to the checklist above.

## Cover and profile grid
- A TikTok video is 9:16, and its cover is cropped to the video's shape. The profile grid shows a **portrait crop, about 3:4, from the center** of the 9:16 cover (the top and bottom ~12.5% are cut).
- A 16:9 image set as a cover of a 9:16 video keeps only its **center ~31%**. So keep every important element inside the **center 4:3 of a 16:9 master**, and use the 9:16 / 3:4 versions as the real TikTok cover.
- Readable at thumbnail size: ≤ 4 words, one face or one clear action, high contrast, no tiny chat or HUD text.

## Location
- TikTok's location tag is a real-world place (POI). Only add one that is honest and relevant (for GTA VI/Leonida clips: a Florida/Miami tag fits the game's setting; for other games, skip it or use the streamer's well-known city only if they publicly share it). Never tag a private person's home or a misleading place.
- Location is optional. Skip it if nothing honest fits.

## Evidence level
Verified here: our files (hashtags, links, lengths, resolution, frames) and TikTok's own Community Guidelines wording on unoriginal content being ineligible for the For You feed. Inferred from marketing/vendor articles (treat as hints, not facts): new-account review windows, post length targets, posting frequency, hashtag counts. Check your own TikTok Studio data before trusting any number here.
