# Pet edge and dialogue code reuse

The approved `.scratch/pet/edge_dialogue/REUSE.md` classifies upstream code.
The implementation adapts only `pet/speech_bubble_text.py:bubble_rect_for_anchor`
from `MerZlin/dsh-pet-indesktop` commit
`34d810b1eadd98d00e7cb9b3b51428a45b5bf03e` into
`kanshan_pet/ui/bubble_geometry.py`.

The adapted function keeps the upstream candidate positions, on-screen check,
overlap preference, and clamped fallback. It limits the bubble size to the
available area before placement, removes unused placement presets, and returns
an empty result when there is no available area. These changes cover narrow
screens and the single-bubble contract. MIT copyright and full license are in
`THIRD_PARTY_NOTICES.md` and `licenses/dsh-pet-indesktop-MIT.txt`.

Upstream pagination, bubble window, assets, and edge-placement code remain
REFERENCE only. Local edge snapping, text typing, dialogue selection, bubble
painting, and PetWindow integration are independent BUILD components. Their
test evidence is recorded in `docs/reports/pet-edge-dialogue.md`.

## 2026-11-20 closeout verification

The local upstream checkout still points to
`34d810b1eadd98d00e7cb9b3b51428a45b5bf03e`. The copied MIT license
matches the upstream LICENSE byte for byte (SHA-256
`1113B91BAA42BDC38B0AFF677BA993E277E59E27C45C14F724016BD5FD6E3607`).
The source header, `THIRD_PARTY_NOTICES.md`, and the full local license remain
in place. No additional upstream code or dependency was imported during
closeout.

The dialogue and geometry focused tests pass (17 passed). During closeout,
the full suite initially reported 65 passed and 5 failed because the
independently built edge snap default had changed from 16 to 48 Qt logical
pixels while its 16/17 boundary tests still described the old contract.
The user then confirmed all manual acceptance for the current feature. The
SPEC and boundary tests were aligned to the current 48/49 contract; edge and
window tests passed (36 passed), and the full suite passed (70 passed).
The temporary failures and their resolution do not change the
ADAPT/REFERENCE/BUILD classification or the license conclusion. See the
delivery report for command evidence and the limits of the user-reported
manual acceptance.
