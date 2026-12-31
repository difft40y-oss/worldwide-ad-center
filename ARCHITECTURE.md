# Worldwide Ad Center (WAC) — Architecture Map

## Runtime & Entrypoints
- Start command: `uvicorn main:app --host 0.0.0.0 --port ${PORT:-10000}` (`WEB_CONCURRENCY=1`)
- `main.py`: Core FastAPI application, HTML response sanitizer (`_wac_batch1_server_clean`), security headers (`Permissions-Policy` middleware), merged tabbed pages, and `ADMIN_PIN`-gated routes (`/documents`, `/analytics`, `/settings` return `HTTP 403` without valid PIN).
- `creators_mod.py`: Isolated FastAPI `APIRouter` for `People's Voice` (`/creators`, `/creators/@{handle}`, `/creators/p/{post_id}`, and `/api/v1/*` creator endpoints).
- `static/wac-merged-tabs.js`: Deferred client-side tab bar placement, language reset (`WAC_EXPLICIT_ENGLISH_RESET`), and popup drawer alignment.
- `requirements.txt`: Python dependencies including `python-multipart` and `Pillow`.

## Key Public & Creator Routes
- `/` — Home hub, 5-pill nav bar, `B1–B6` inventory slots, USD master pricing reference.
- `/directory` — Directory and 35 sectors (free of tender `BID` cards).
- `/tenders` — Four active global procurement notices (`BID-98001` to `BID-98004`) with `UTC` deadlines.
- `/agencies` and `/advertise` — Approval-first workflow (`Submit for Admin Approval`).
- `/status` — Public reference ID lookup (`AD-`, `BID-`, `MSG-`, `BLK-`) without exposing private fields.
- `/contact` — 5-category inquiry form (`General`, `Agency`, `Partnership`, `Complaint`, `Suggestion`) supporting `?type=` preselection and returning `MSG-` reference IDs.
- `/disclaimer`, `/promise`, `/about`, `/ads-policy`, `/privacy`, `/terms` — Policy and trust pages including the plain-language Creator Licence & privacy rules (`#wac-creator-licence`).
- `/creators` — `People's Voice` (`?tab=feed`, `?tab=publish`, `?tab=profile`, `?tab=market`), `/creators/@{handle}`, and `/creators/p/{post_id}`.

## `People's Voice` Database Tables (`wac_creators.db`)
- `creator_profiles`: `user_key`, `handle` (unique lowercase; reserved names blocked), `display_name`, `identity_mode` (`real`, `pseudonym`, `username`), `bio`, `badge_label`, `created_at`.
- `creator_posts`: `id`, `user_key`, `title`, `body`, `category`, `tags`, `lang`, `media_path`, `media_meta_json`, `source_url`, `promo_opt_in` (default `0`), `for_sale`, `price_usd`, `currency`, `delivery_note`, `status` (`pending` by default), `admin_note`, `created_at`, `updated_at`.
- `creator_reports`: `id`, `post_id`, `reporter_key`, `reason`, `details`, `status`, `admin_note`, `created_at`.
- `creator_audit_log`: `id`, `actor_role`, `action`, `target_type`, `target_id`, `note`, `created_at`.

## Automated Media Upload Gate
- Accepted formats: genuine `JPG`, `PNG`, or `WEBP` verified via magic bytes.
- Max raw upload: `10 MB` (`320 px` to `6000 px` input edge; normalized to `<= 1600 px` max edge in `WEBP` with EXIF/GPS stripped).
- Moderation API: `GET /api/v1/admin/creators/queue` and `POST /api/v1/admin/creators/{post_id}/decision` require `X-Admin-Pin` (`ADMIN_PIN` or `WAC_MODERATOR_PIN` with `X-Staff-Role: moderator`).

## Rollback Tags
- `pre-clean-ea7fc67`
- `pre-phase3-creators`
- `checkpoint-pause`
- `checkpoint-phase3-verified`
