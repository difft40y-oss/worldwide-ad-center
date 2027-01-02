# Worldwide Ad Center (WAC) — Phase 4 Creator Market Terms Addendum (Draft)

**Status:** Draft for legal review only. Live checkout, payment collection, and seller payouts remain locked until government registration, tax/PAN/VAT setup, legal advisor review, payment-provider authorization, and final owner approval are completed. While locked, no payment, earning, or refund promise is published.

**Effective Date:** [Insert Effective Date Upon Official Registration and Approval]
**Operator:** Worldwide Ad Center (WAC) ([Insert Registered Legal Entity Name, Registered Address, and Registration Number])
**Governing Law & Venue:** This addendum shall be governed by the laws of Nepal. Competent court venue: [to be confirmed after registration and legal advice].

## 1. Scope and Platform Role
1.1 This Addendum supplements the Worldwide Ad Center (WAC) Terms of Service and Privacy Policy for optional "For Sale" listings under People's Voice (`/creators?tab=market`).
1.2 WAC operates as a listing, moderation, and record-keeping platform. WAC is not a bank, deposit-taking institution, or regulated payment institution, and does not guarantee views, reach, inquiries, or sales.
1.3 All payment collection and seller payouts occur solely through approved third-party payment channels listed by WAC after owner approval (`[Insert Approved Third-Party Payment Provider Upon Owner Approval]`). No personal account collection in WAC's name is permitted prior to registration.
1.4 Applicable tax, PAN/VAT, and receipt wording (`[Insert Tax, PAN/VAT, and Receipt Details Upon Registration]`) will be added only after official registration.

## 2. Seller Verification and Privacy
2.1 Only registered creators with an active, unique, non-reserved `@handle`, zero unresolved copyright or safety reports, and an approved seller verification status (`verified`) may offer items for sale.
2.2 WAC collects only the minimum verification and payout fields required by the approved payment provider and applicable tax or receipt rules. Verification records are stored in restricted administrative storage and are never published on public profiles (`/creators/@handle`), post pages, or public status lookups (`/status`).
2.3 Inquiries between buyers, sellers, and WAC are routed through official WAC forms without publishing private email addresses or phone numbers.

## 3. Listing Review and Prohibited Items
3.1 Every "For Sale" listing follows an approval-first workflow: Draft Submission -> Admin/Moderator Review -> Public Listing. Any edit to title, price, delivery terms, or product media automatically returns the listing to `pending` status for fresh review.
3.2 Prices display in USD master format (`$XX.XX USD`, with matching numeric `€XX.XX EUR` reference where shown), alongside delivery type (`digital` or `physical`), expected delivery timeframe, and any applicable fee line prior to order confirmation.
3.3 Sellers must hold all rights required to sell and deliver each listed work. Pirated files, stolen artwork, counterfeit goods, adult or explicit material, weapons, regulated medicines, and deceptive financial or health claims are prohibited and subject to immediate removal.

## 4. Creator Ownership and Licence
4.1 Creators retain full ownership of original text, artwork, and images submitted to People's Voice.
4.2 Submitting a listing grants WAC a non-exclusive, royalty-free licence to host, resize, strip EXIF/GPS camera metadata, review, and display approved listing materials while active.
4.3 Optional promotional display consent (`promo_opt_in`) is unchecked by default and may be withdrawn at any time.

## 5. Orders, Delivery Proof, and 7-Day Confirmation Window
5.1 Each approved order receives a prefixed reference ID (`ORD-XXXXXX`) trackable on `/status` for public stage and date updates only, without exposing buyer or seller contact details.
5.2 Sellers must upload delivery proof within the stated delivery window: a carrier tracking number and dispatch receipt for physical items, or a verified file hash and delivery timestamp for digital items.
5.3 The 7-day (168-hour) confirmation clock starts only once valid delivery proof is recorded in the system, with the deadline displayed to both buyer and creator in UTC and Nepal Time (`Asia/Kathmandu`, `GMT+05:45`):
- (a) **Confirm Received:** The buyer may confirm receipt at any time during the 168-hour window, marking the order `completed`.
- (b) **Open Dispute:** The buyer may open a dispute within the 168-hour window, pausing completion immediately and routing the order to review.
- (c) **Window Expiry:** If 168 hours elapse after recorded delivery proof with no dispute opened, the order moves to `window_elapsed_pending_admin` for admin finance review. No automatic money release occurs without admin finance review.

## 6. Disputes, Evidence, and Refund Rules (Subject to Legal Advisor Review Before Launch)
6.1 Once a dispute opens (`disputed`), both buyer and seller have 72 hours (displayed in both UTC and Nepal Time, `GMT+05:45`) to submit written notes and supporting images (`JPG`, `PNG`, or `WEBP` up to `10 MB`, with EXIF/GPS metadata stripped on upload). Private dispute evidence is visible only to the involved buyer, involved creator, and authorized admin staff.
6.2 Review outcomes apply as follows, subject to mandatory consumer protection laws and final legal advisor wording before launch:
- (a) **Non-delivery:** Full refund recorded if the seller fails to provide valid delivery proof within 72 hours of dispute notice.
- (b) **Material mismatch:** Full refund, partial refund, or agreed replacement if the delivered item or file materially differs from the approved listing snapshot.
- (c) **Copyright or stolen work:** Immediate listing removal (`unpublished`), full refund recorded for affected open orders, and an internal audit entry.
- (d) **Digital change of mind:** Delivered digital items are non-refundable only when the delivered file matches the approved preview and is not corrupted or materially misdescribed.
6.3 Each party may submit one written appeal within 7 days (displayed in UTC and Nepal Time, `GMT+05:45`) of a logged decision. Moderation and finance actions are recorded in immutable audit logs (`actor_role`, `action`, `target_type`, `target_id`, `note`, `created_at`).

## 7. Removal, Retention, and Amendments
7.1 Creators may request removal of active listings via Contact Admin (Complaint or Copyright category). Removal hides public listings promptly, subject to legally required transaction records, tax receipts, moderation/audit logs, and routine backup cycles.
7.2 Material updates to this Addendum will be posted with an updated effective date prior to taking effect for new orders.
