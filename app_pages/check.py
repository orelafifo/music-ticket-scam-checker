"""The "Check a listing" page of the app (app.py opens it).

Step 1 reads a screenshot, removes personal details and collects context.
Step 2 asks the AI the yes/no questions about the cleaned text, scores the
answers together with the Step 1 answers, and shows the verdict with reasons.
"""

from __future__ import annotations

import hashlib
import logging
import sys
import time
from datetime import date
from urllib.parse import quote

import streamlit as st
from dotenv import load_dotenv
from PIL import Image

from scam_checker.check_log import log_check
from scam_checker.context import website_records
from scam_checker.context.artists import load_artist_suggestions
from scam_checker.context.event_check import EventReport
from scam_checker.context.event_check import check_event as look_up_event
from scam_checker.context.event_details import read_event_details
from scam_checker.context.link_check import LinkReport, WebsiteLookups, check_link
from scam_checker.context.seller import (
    ANSWER_TIP,
    EXAMPLE_ANSWERS,
    OLDEST_JOIN_YEAR,
    QUICK_PICKS,
    KeywordSourceCategoriser,
    SellerAccount,
    SellerSource,
    months_since,
    parse_join_year,
)
from scam_checker.context.where_found import OTHER, WEBSITE, WHERE_FOUND_OPTIONS
from scam_checker.cropper import choose_crop
from scam_checker.demo_link import show_demo_link
from scam_checker.experience_log import log_rating
from scam_checker.local_ai import CHECKER_NOT_READY, LocalAIError
from scam_checker.privacy.ai_names import OllamaNameFinder
from scam_checker.privacy.cleaner import CleaningReport
from scam_checker.privacy.names import CachedNameFinder, CombinedNameFinder, NameFinder, SpacyNameFinder
from scam_checker.prompt_injection import find_injection_attempts
from scam_checker.scoring.ask_ai import AIAnswers, OllamaAsker
from scam_checker.scoring.library import Library
from scam_checker.scoring.questions import QUESTION_IDS
from scam_checker.scoring.scorer import ScoringModel, Verdict
from scam_checker.screenshot.image_prep import (
    CropBox,
    UnsafeUploadError,
    check_upload,
    crop_image,
    fingerprint,
    fit_for_display,
    open_image,
)
from scam_checker.screenshot.ocr import CachedTextReader, OllamaVisionReader
from scam_checker.step1 import Step1Result, read_and_clean_screenshot
from scam_checker.step2 import SCORING_FILE, STEP2_MODEL, answer_questions, check_listing

load_dotenv()  # reads the optional Google Safe Browsing key from a local .env file

# Developer mode shows what Step 1 hands to Step 2. Users never see it.
# Turn it on with:  streamlit run app.py -- --debug
DEVELOPER_MODE = "--debug" in sys.argv[1:]
# The cleaned text is a step of its own only in developer mode, so users answer one step fewer.
STEP_COUNT = 6 if DEVELOPER_MODE else 5
SELLER_STEP = STEP_COUNT - 1
PAGE_WIDTH = 760  # pixels; narrower screens use their full width


# --- shared, heavy resources (hold models only, never user data) -------------


@st.cache_resource(show_spinner=False)
def shared_vision_reader() -> OllamaVisionReader:
    return OllamaVisionReader()


@st.cache_resource(show_spinner="Loading the name finder (first time only)...")
def shared_spacy_finder() -> SpacyNameFinder:
    return SpacyNameFinder()


@st.cache_resource(show_spinner=False)
def shared_ai_name_finder() -> OllamaNameFinder:
    return OllamaNameFinder()


@st.cache_resource(show_spinner=False)
def shared_asker() -> OllamaAsker:
    return OllamaAsker(STEP2_MODEL)


@st.cache_resource(show_spinner=False)
def shared_library() -> Library:
    return Library.load()


@st.cache_resource(show_spinner=False)
def shared_scoring() -> ScoringModel | None:
    return ScoringModel.load(SCORING_FILE) if SCORING_FILE.exists() else None


# Public records about a website change slowly, so each is looked up at most once a day.
@st.cache_data(ttl=24 * 3600, show_spinner=False)
def cached_domain_age(domain: str) -> int | None:
    return website_records.lookup_domain_age_days(domain)


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def cached_certificate_age(domain: str) -> int | None:
    return website_records.lookup_certificate_age_days(domain)


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def cached_blocklist(domain: str) -> bool | None:
    return website_records.lookup_on_blocklist(domain)


CACHED_LOOKUPS = WebsiteLookups(cached_domain_age, cached_certificate_age, cached_blocklist)


def session_text_reader() -> CachedTextReader:
    # One cache per visitor: it holds text before cleaning, so it is never shared.
    if "text_reader" not in st.session_state:
        st.session_state.text_reader = CachedTextReader(shared_vision_reader())
    return st.session_state.text_reader


def session_name_finder() -> NameFinder:
    """spaCy and the AI together: a name either one finds is removed."""
    # The AI's answers are cached per visitor, because they come from that visitor's text.
    if "ai_name_finder" not in st.session_state:
        st.session_state.ai_name_finder = CachedNameFinder(shared_ai_name_finder())
    return CombinedNameFinder(shared_spacy_finder(), st.session_state.ai_name_finder)


# --- page sections, in the order the user sees them --------------------------


def fresh_key(name: str) -> str:
    """Widget keys change with each new check, so "Start a new check" empties every box.

    They all start with "check-", so app.py can keep the answers when the user visits another page.
    """
    return f"check-{name}-{st.session_state.get('check_round', 0)}"


def show_header() -> None:
    title, reset = st.columns([2, 1], vertical_alignment="center")
    title.title("🔍 Check a listing")
    with reset:
        show_new_check_button("top")
    st.caption("Upload a screenshot of a ticket listing or chat, answer a few questions, and get a scam check.")
    show_demo_link()


def ask_for_artist() -> str:
    st.subheader("1. Which artist are the tickets for?")
    artist = st.selectbox(
        "Start typing to see suggestions. You can type any artist.",
        options=load_artist_suggestions(),
        index=None,
        placeholder="e.g. Taylor Swift",
        accept_new_options=True,
        key=fresh_key("artist"),
    )
    st.caption("We ask first so we never remove the artist's name by mistake.")
    return (artist or "").strip()


def ask_where_tickets_were_found() -> tuple[str, LinkReport | None]:
    st.subheader("2. Where did you find the tickets?")
    choice = st.selectbox(
        "Where did you find the tickets?",
        WHERE_FOUND_OPTIONS,
        index=None,
        placeholder="Choose one",
        label_visibility="collapsed",
        key=fresh_key("where-found"),
    )
    if choice == OTHER:
        return st.text_input(
            "Where was it?", placeholder="e.g. a Discord server", key=fresh_key("where-other")
        ).strip(), None
    if choice == WEBSITE:
        return WEBSITE, ask_for_link()
    return choice or "", None


def ask_for_link() -> LinkReport | None:
    link = st.text_input("Paste the website link", placeholder="https://...", key=fresh_key("link"))
    st.caption("We never open the link. We only check the address and public records about it.")
    if not link.strip():
        return None
    with st.spinner("Checking the website..."):
        report = check_link(link, CACHED_LOOKUPS)
    for note in report.notes:
        st.markdown(f"- {note}")
    if DEVELOPER_MODE:
        for note in report.developer_notes:
            st.caption(f"Developer mode: {note}")
    return report


def ask_for_screenshot(artist: str) -> bytes | None:
    st.subheader("3. Upload a screenshot")
    st.info("💡 Tip: try to capture **only** the listing or chat, not your whole screen.")
    if not artist:
        st.caption("🔒 Choose the artist in step 1 first: that unlocks the upload.")
    upload_key = fresh_key("screenshot")
    # The upload box empties when the user visits another page, so the screenshot is kept here
    # (this visitor only, cleared by "Start a new check"). Its key is missing only after such a visit.
    back_from_another_page = upload_key not in st.session_state
    upload = st.file_uploader(
        "Screenshot (PNG or JPG)",
        type=["png", "jpg", "jpeg"],
        disabled=not artist,
        key=upload_key,
        help="Type the artist's name first." if not artist else None,
    )
    if upload:
        image_bytes = upload.getvalue()
        try:
            check_upload(image_bytes)  # security: only real, reasonably sized PNG or JPG screenshots
        except UnsafeUploadError as problem:
            st.error(str(problem))
            return None
        st.session_state.saved_screenshot = (upload.name, image_bytes)
        st.session_state.pop("keep_saved_screenshot", None)
        return image_bytes
    saved = st.session_state.get("saved_screenshot")
    if saved and (back_from_another_page or st.session_state.get("keep_saved_screenshot")):
        st.session_state.keep_saved_screenshot = True  # until the user uploads or removes one
        st.caption(f"📎 Using the screenshot you uploaded earlier ({saved[0]}). Upload another to replace it.")
        if not st.button("Remove it"):
            return saved[1]
    st.session_state.pop("saved_screenshot", None)  # the user removed it
    st.session_state.pop("keep_saved_screenshot", None)
    return None


def ask_for_crop(image: Image.Image) -> CropBox | None:
    """The uploaded screenshot with the crop box on it. None if the box is left around the whole picture."""
    show_crop_example()
    st.markdown("**Crop your screenshot (optional):** drag the black points to keep just the listing or messages.")
    st.caption("To check the whole screenshot, leave the box as it is.")
    # The cropper draws the image at its full size, which runs past the questions column, so a
    # smaller copy is shown and the box is scaled back to the full-quality image that gets read.
    shown, scale = fit_for_display(image, CROPPER_MAX_WIDTH, CROPPER_MAX_HEIGHT)
    crop_box = remembered_crop(shown).scaled_to(image.size, scale)
    return None if crop_box.covers_most_of(image.size) else crop_box


def remembered_crop(shown: Image.Image) -> CropBox:
    """The crop box, put back where the user left it if they have been to another page.

    Streamlit forgets the box on such a visit. Without this, the crop, and so the result, would be lost.
    """
    screenshot_id = fingerprint(shown.tobytes())
    key = f"crop-box-{screenshot_id}-{st.session_state.get('check_round', 0)}"
    if key not in st.session_state:  # first time for this screenshot, or back from another page
        last_id, last_box = st.session_state.get("last_crop", ("", None))
        st.session_state.crop_start = last_box if last_id == screenshot_id else None
    box = choose_crop(shown, key, st.session_state.crop_start)
    st.session_state.last_crop = (screenshot_id, box)
    return box


CROPPER_MAX_WIDTH = 450  # fits the page column
CROPPER_MAX_HEIGHT = 700
CROP_EXAMPLE = "examples/reddit_crop_example.png"
CROP_EXAMPLE_WIDTH = 560  # shrinks to fit a phone


def show_crop_example() -> None:
    """A before and after, shown once a screenshot is uploaded, just above the user's own."""
    st.markdown("**Example crop:** keep **just the listing or messages**, without names, phone bars or comments.")
    # A text alternative for screen readers (WCAG 1.1.1 Non-text content).
    st.image(
        CROP_EXAMPLE,
        width=CROP_EXAMPLE_WIDTH,
        alt="Before: a whole Reddit page, with the crop box around the post. After: just the post, without the "
        "phone bar, the seller's username or the comments.",
    )


def show_ai_problem(problem: LocalAIError) -> None:
    """A plain message for users; the technical fix goes to the terminal (and developer mode)."""
    st.error(str(problem))
    if problem.fix:
        logging.warning("Checker problem: %s", problem.fix)
        if DEVELOPER_MODE:
            st.caption(f"Developer mode: {problem.fix}")


def read_screenshot(image_bytes: bytes, crop_box: CropBox | None, artist: str, remove_bars: bool) -> CleaningReport:
    image = crop_image(open_image(image_bytes), crop_box)
    try:
        with st.spinner("Reading the screenshot and removing personal details (the first one can take a minute)..."):
            return read_and_clean_screenshot(
                image,
                fingerprint(image_bytes, crop_box),
                session_text_reader(),
                session_name_finder(),
                artist,
                remove_bars,
            )
    except LocalAIError as problem:
        show_ai_problem(problem)
        st.stop()


def show_cleaned_text(report: CleaningReport) -> str:
    if not DEVELOPER_MODE:  # users only need to know it worked; the text itself is for building and testing
        st.success("✓ Screenshot read and personal details removed")
        return report.cleaned_text
    st.subheader("4. Check the cleaned text")
    st.caption(report.summary())
    st.text_area("Text that will be checked", report.cleaned_text, disabled=True, height=150)
    return report.cleaned_text


@st.cache_data(show_spinner="Checking the event...", ttl=3600)
def cached_event_check(artist: str, venue: str, event_date_iso: str) -> EventReport:
    # Only the artist's name (and the month, for Skiddle) is sent, never the listing.
    return look_up_event(artist, venue, date.fromisoformat(event_date_iso) if event_date_iso else None)


def check_event(artist: str, cleaned_text: str) -> EventReport:
    """Reads the venue and date from the listing and checks them. No extra step for the user."""
    details = read_event_details(cleaned_text)
    event_date = details.event_date.isoformat() if details.event_date else ""
    report = cached_event_check(artist, details.venue, event_date)
    show_event_result(report)
    return report


def show_event_result(report: EventReport) -> None:
    st.markdown("**Event check**")
    if report.mismatch:
        official = ", ".join(x for x in (report.official_venue, report.official_date) if x)
        st.error(f"This doesn't match the official event. The closest official date is {official}.")
    elif report.found:
        st.success(f"✓ Event confirmed: {report.official_venue}, {report.official_date}")
        if report.before_on_sale:
            st.warning("These tickets are offered before the official general sale.")
    else:
        st.caption("We couldn't confirm this event (it may not be listed on Ticketmaster or Skiddle).")
    if "Skiddle" in report.source:
        st.caption("Event data from Skiddle.")


def ask_how_seller_was_found() -> tuple[str, SellerSource]:
    st.subheader(f"{SELLER_STEP}. How did you come across this seller?")
    st.info(f"💡 Tip: {ANSWER_TIP}")
    quick_pick = st.pills("Quick pick", list(QUICK_PICKS), key=fresh_key("quick-pick"))
    answer = st.text_input(
        "Or describe it in your own words", placeholder="e.g. " + EXAMPLE_ANSWERS[0], key=fresh_key("seller-words")
    )
    st.caption("Examples: " + " · ".join(f'"{example}"' for example in EXAMPLE_ANSWERS))
    if answer.strip():  # the user's own words win over a quick pick
        return answer.strip(), KeywordSourceCategoriser().categorise(answer)
    return quick_pick or "", QUICK_PICKS.get(quick_pick, SellerSource.UNKNOWN)


OLDEST_YEAR_LISTED = 2006


def ask_number_or_not_available(column, label: str, key: str) -> int | None:
    # The tick box sits under the number box but decides whether it's usable,
    # so its current value is read from session state before either is drawn.
    not_available = st.session_state.get(f"{key}-na", False)
    value = column.number_input(label, min_value=0, step=1, value=None, disabled=not_available, key=key)
    column.checkbox("Not shown", key=f"{key}-na")
    return None if not_available or value is None else int(value)


def ask_about_seller_account() -> tuple[SellerAccount, list[str]]:
    """The account details, and what still needs answering ("Not shown" counts as an answer)."""
    st.subheader(f"{STEP_COUNT}. About the seller's account")
    st.caption(
        'If you can\'t see it, choose "Not shown". Most apps show when an account joined, e.g. "Joined March 2024". '
        "If the year isn't in the list, type it in."
    )
    # Side by side, narrow boxes: followers, then the month and year the account joined.
    followers_box, month_box, year_box, _ = st.columns([1.2, 1.2, 1, 0.6])
    followers = ask_number_or_not_available(followers_box, "Follower count", fresh_key("followers"))
    followers_answered = followers is not None or st.session_state.get(f"{fresh_key('followers')}-na", False)
    month = month_box.selectbox("Joined (month)", ["Not shown", *MONTH_NAMES], key=fresh_key("joined-month"))
    year_choice = year_box.selectbox(
        "Joined (year)",
        ["Not shown", *(str(year) for year in range(date.today().year, OLDEST_YEAR_LISTED - 1, -1))],
        accept_new_options=True,  # older years can be typed
        key=fresh_key("joined-year"),
    )
    missing = [] if followers_answered else ['the follower count (or tick "Not shown")']
    age_months = None
    if year_choice and year_choice != "Not shown":
        year = parse_join_year(year_choice, date.today())
        if year is None:
            problem = f"a year between {OLDEST_JOIN_YEAR} and {date.today().year}"
            st.error(f'"{year_choice}" isn\'t a year we can use. Type {problem}, or choose "Not shown".')
            missing.append("the year the account joined")
        else:
            month_number = None if month == "Not shown" else MONTH_NAMES.index(month) + 1
            age_months = months_since(year, month_number, date.today())
    return SellerAccount(follower_count=followers, account_age_months=age_months), missing


def show_developer_view(result: Step1Result, answers: AIAnswers | None, verdict: Verdict | None) -> None:
    if not DEVELOPER_MODE:
        return
    st.divider()
    # Uncleaned text, shown only on the developer's own machine to check what the model read.
    st.caption("Developer mode: what Qwen read, before cleaning")
    st.text_area("Raw reading", "\n".join(session_text_reader().latest_lines), disabled=True, height=150)
    show_injection_attempts(result.cleaned_text)
    st.caption("Developer mode: what Step 1 hands to Step 2")
    st.json(result.to_dict(), expanded=False)
    if answers is not None and verdict is not None:
        st.caption(
            f"Developer mode: scam score {verdict.scam_probability} (warning level {shared_scoring().warning_level})"
        )
        st.json({q: a for q, a in answers.answers.items() if a != "no"}, expanded=False)


def show_injection_attempts(cleaned_text: str) -> None:
    """Developer mode only: lines that try to give the AI orders (security risk 2)."""
    attempts = find_injection_attempts(cleaned_text)
    if not attempts:
        st.caption("Developer mode: no attempt to give the AI orders found in the listing")
        return
    found = "\n".join(f"- {line}" for line in attempts)
    st.warning(
        "Developer mode: possible attempt to trick the AI found:\n\n"
        f"{found}\n\n"
        "It is sent to the AI only as listing text, marked as data, never as an instruction. "
        "Compare the answers below with the same listing without these lines."
    )


def ai_answers_for(cleaned_text: str) -> AIAnswers:
    """The AI's answers depend only on the cleaned text, so each text is asked once per visitor."""
    stored = st.session_state.setdefault("ai_answers", {})
    if cleaned_text not in stored:
        with st.spinner("Checking the listing (this takes about 15 seconds)..."):
            stored[cleaned_text] = answer_questions(cleaned_text, shared_asker(), shared_library())
    return stored[cleaned_text]


RISK_ICONS = {"High": "🔴", "Medium": "🟠", "Low": "🟢"}
MONTH_NAMES = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]  # noqa: E501


def unanswered_questions(result: Step1Result, missing_about_account: list[str]) -> list[str]:
    """Every question must be answered before the check runs ("Not shown" counts as an answer)."""
    missing = []
    if not result.where_found:
        missing.append("where you found the tickets")
    elif result.where_found == WEBSITE and result.link is None:
        missing.append("the website link")
    if not result.seller_source_answer:
        missing.append("how you came across the seller")
    return missing + missing_about_account


def show_verdict(result: Step1Result, missing: list[str]) -> tuple[AIAnswers | None, Verdict | None]:
    scoring = shared_scoring()
    if scoring is None or scoring.question_ids != list(QUESTION_IDS):
        show_ai_problem(
            LocalAIError(
                CHECKER_NOT_READY,
                fix="The scoring isn't saved yet, or was saved for older questions. In the terminal run: "
                "python scripts/train_scoring.py --answers data/step2/answers_qwen_rag.csv --cost-false-alarm 20",
            )
        )
        return None, None
    text_id = hashlib.sha256(result.cleaned_text.encode()).hexdigest()
    started = time.perf_counter()
    check_pressed = st.button("Check for scams", type="primary", use_container_width=True, disabled=bool(missing))
    if missing:
        st.warning("Please answer every question first. Still to answer: " + "; ".join(missing) + ".")
        return None, None
    if check_pressed:
        st.session_state.text_to_check = text_id
    if st.session_state.get("text_to_check") != text_id:
        st.caption("All questions answered. Press Check for scams.")
        return None, None
    try:
        answers = ai_answers_for(result.cleaned_text)
    except LocalAIError as problem:
        show_ai_problem(problem)
        return None, None
    # Changing an answer above updates the verdict straight away: only the AI step is slow.
    check = check_listing(result, answers, scoring)
    if check_pressed:  # one log line per press of the button (time, models, result; never the text)
        log_check(check, time.perf_counter() - started)
    with st.container(border=True):
        show_result(check)
    ask_about_experience(text_id, check.risk)
    show_learn_more_links()
    show_new_check_button("after-result")
    return answers, check.verdict


def score_text(score_percent: int) -> str:
    """Never "100%": the score is an estimate from warning signs, not proof."""
    return "Over 99%" if score_percent > 99 else f"{score_percent}%"


def show_result(check) -> None:
    verdict = check.verdict
    headline = f"{RISK_ICONS[check.risk]} {check.risk} risk"
    if check.risk == "High":
        st.error(f"### {headline}\nThis has strong signs of a scam. Don't pay until you've read the points below.")
    elif check.risk == "Medium":
        st.warning(f"### {headline}\nThere are some warning signs. Check the points below before you pay.")
    else:
        st.success(f"### {headline}\nNo strong scam signs found.")
    st.metric("Scam risk score", score_text(check.score_percent), help="Worked out from the warning signs found.")
    for reason in check.forced_by:
        st.caption(f"High risk because: {reason} This always gives a warning.")
    # One sign per line, with the emoji as the bullet.
    if verdict.reasons:
        st.markdown("**Warning signs:**  \n" + "  \n".join(f"🚩 {reason}" for reason in verdict.reasons))
    if verdict.good_signs:
        st.markdown("**Good signs:**  \n" + "  \n".join(f"✅ {sign}" for sign in verdict.good_signs))
    for tip in verdict.tips:
        st.info(f"💡 {tip}")
    if check.next_steps:
        st.markdown("**What to do next:**\n" + "\n".join(f"{n}. {step}" for n, step in enumerate(check.next_steps, 1)))
    st.markdown(f"**{check.closing}**")


# --- "How was your experience?" (anonymous, never used for scoring) --------

# Each face: the word saved in the log, the label people see, its colour and its mouth.
EXPERIENCE_FACES = [
    ("good", "Good", "#16a34a", "M30 62 Q50 80 70 62"),
    ("okay", "Okay", "#eab308", "M32 66 L68 66"),
    ("bad", "Bad", "#ef4444", "M30 72 Q50 54 70 72"),
]
THANKS = {
    "good": "😊 Thanks, glad it helped!",
    "okay": "😐 Thanks for letting us know.",
    "bad": "☹️ Sorry it wasn't better. Thanks for telling us.",
}


def face_svg(colour: str, mouth: str) -> str:
    """A line-drawn face (eyes and mouth) as a CSS background, so no image files are needed."""
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" fill="none" stroke="{colour}" '
        'stroke-width="7" stroke-linecap="round">'
        f'<ellipse cx="36" cy="40" rx="4" ry="7" fill="{colour}" stroke="none"/>'
        f'<ellipse cx="64" cy="40" rx="4" ry="7" fill="{colour}" stroke="none"/>'
        f'<path d="{mouth}"/></svg>'
    )
    return f'url("data:image/svg+xml,{quote(svg)}")'


def experience_css() -> str:
    """Round faces with a coloured ring that glows gently, and more on hover or keyboard focus."""
    rules = [
        ".st-key-experience-faces { justify-content: center; gap: 1.2rem; }",
        ".st-key-experience-faces p.face-label { text-align: center; font-weight: 600; margin: 0.3rem 0 0; }",
    ]
    for name, _, colour, mouth in EXPERIENCE_FACES:
        selector = f".st-key-face-{name} button"
        rules.append(
            f"{selector} {{ width: 84px; height: 84px; border-radius: 50%; border: 5px solid {colour}; "
            f"background: {face_svg(colour, mouth)} center / 100% no-repeat; font-size: 0; "
            f"box-shadow: 0 0 12px 2px {colour}99; animation: glow-{name} 2.4s ease-in-out infinite; "
            "transition: transform 0.15s; }"
        )
        # The word stays in the button for screen readers, but only the face is drawn.
        rules.append(f"{selector} p {{ font-size: 0; }}")
        rules.append(
            f"{selector}:hover, {selector}:focus-visible {{ transform: scale(1.12); border-color: {colour}; "
            f"box-shadow: 0 0 26px 8px {colour}cc; outline: none; }}"
        )
        rules.append(
            f"@keyframes glow-{name} {{ 0%, 100% {{ box-shadow: 0 0 10px 1px {colour}80; }} "
            f"50% {{ box-shadow: 0 0 22px 6px {colour}cc; }} }}"
        )
    # People who ask their computer for less motion get a steady glow instead.
    rules.append("@media (prefers-reduced-motion: reduce) { .st-key-experience-faces button { animation: none; } }")
    return "<style>" + "\n".join(rules) + "</style>"


def save_experience(rated_key: str, rating: str, risk: str) -> None:
    st.session_state[rated_key] = rating
    log_rating(rating, risk)  # only the time, the face and the risk level shown


def ask_about_experience(text_id: str, risk: str) -> None:
    """One tap after each check. Anonymous: only the face is saved, never used to score listings."""
    rated_key = f"experience-{text_id}"
    with st.container(border=True):
        if rated_key in st.session_state:
            st.markdown(f"**{THANKS[st.session_state[rated_key]]}**")
            return
        st.markdown("<h4 style='text-align:center'>How was your experience?</h4>", unsafe_allow_html=True)
        st.markdown(experience_css(), unsafe_allow_html=True)
        with st.container(horizontal=True, key="experience-faces"):
            for name, label, _, _ in EXPERIENCE_FACES:
                with st.container(horizontal_alignment="center", width="content"):
                    st.button(
                        label,
                        key=f"face-{name}",
                        on_click=save_experience,
                        args=(rated_key, name, risk),
                    )
                    st.markdown(f"<p class='face-label'>{label}</p>", unsafe_allow_html=True)
        st.caption("Anonymous: only the face you pick is saved, on this computer.")


def show_learn_more_links() -> None:
    st.page_link("app_pages/how_it_works.py", label="**Want to know how the scam checker works? Click here**", icon="⚙️")
    st.page_link(
        "app_pages/spot_the_scam.py", label="**Want to know the warning signs of a scam? Click here**", icon="🚩"
    )


def show_new_check_button(place: str) -> None:
    """Clears everything this visitor entered, including the stored screenshot text.

    Shown at the top of the page and again after a result, so it needs a key for each place.
    """
    if st.button("↺ Start a new check", key=f"new-check-{place}", help="Clears everything", use_container_width=True):
        new_round = st.session_state.get("check_round", 0) + 1
        st.session_state.clear()
        st.session_state.check_round = new_round  # new widget keys, so every box starts empty
        st.rerun()


# --- the page ----------------------------------------------------------------


def wait_for_read_button(screenshot_id: str) -> bool:
    """Read only when asked, so dragging the crop box doesn't re-read the image each time."""
    if st.button("Read the screenshot", type="primary"):
        st.session_state.screenshot_to_read = screenshot_id
    return st.session_state.get("screenshot_to_read") == screenshot_id


def screenshot_steps(artist: str, image_bytes: bytes) -> tuple[str, CleaningReport] | None:
    """Crop, read and clean. Returns (final text, report), or None until the user presses Read."""
    crop_box = ask_for_crop(open_image(image_bytes))
    # Bars are always removed for privacy, unless the user cropped: then they
    # chose the area themselves, and trimming more could cut off the listing.
    remove_bars = crop_box is None
    screenshot_id = fingerprint(image_bytes, crop_box)
    if not wait_for_read_button(screenshot_id):
        return None
    report = read_screenshot(image_bytes, crop_box, artist, remove_bars)
    return show_cleaned_text(report), report


def show_progress(bar, steps_done: int) -> None:
    text = (
        f"All {STEP_COUNT} steps answered"
        if steps_done >= STEP_COUNT
        else f"{steps_done} of {STEP_COUNT} steps answered"
    )
    bar.progress(steps_done / STEP_COUNT, text=text)


def main() -> None:
    show_header()
    progress_bar = st.empty()
    artist = ask_for_artist()
    where_found, link = ask_where_tickets_were_found()
    image_bytes = ask_for_screenshot(artist)
    where_answered = bool(where_found) and not (where_found == WEBSITE and link is None)
    show_progress(progress_bar, bool(artist) + where_answered + bool(image_bytes))
    if not (artist and image_bytes):
        return
    screenshot_result = screenshot_steps(artist, image_bytes)
    if screenshot_result is None:
        return
    final_text, report = screenshot_result
    event = check_event(artist, final_text)
    seller_answer, seller_source = ask_how_seller_was_found()
    seller_account, missing_about_account = ask_about_seller_account()
    # Steps before the seller questions: artist, where found, screenshot (and the cleaned text in developer mode).
    done_before_seller = 1 + where_answered + (SELLER_STEP - 3)
    show_progress(progress_bar, done_before_seller + bool(seller_answer) + (not missing_about_account))
    result = Step1Result(
        artist=artist,
        where_found=where_found,
        cleaned_text=final_text,
        removed_counts=dict(report.removed_counts),
        link=link,
        seller_source_answer=seller_answer,
        seller_source=seller_source,
        seller_account=seller_account,
        event=event,
    )
    st.divider()
    answers, verdict = show_verdict(result, unanswered_questions(result, missing_about_account))
    show_developer_view(result, answers, verdict)


# One centred column, so the questions, the button and the result follow each other down the page.
with st.container(horizontal_alignment="center"), st.container(width=PAGE_WIDTH):
    main()
