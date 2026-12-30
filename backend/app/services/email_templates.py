from dataclasses import dataclass
from html import escape
from typing import Any

SUPPORTED_EMAIL_LANGUAGES = ("en", "hi", "pa")


@dataclass(frozen=True)
class RenderedEmail:
    template_key: str
    language: str
    subject: str
    html_body: str
    text_body: str


def _normalize_lang(language: str | None) -> str:
    if not language:
        return "en"
    code = language.strip().lower().split("-")[0]
    return code if code in SUPPORTED_EMAIL_LANGUAGES else "en"


def _esc(val: Any, fallback: str = "") -> str:
    if val is None or val == "":
        return escape(fallback)
    return escape(str(val), quote=True)


def _safe_url(url: str | None) -> str | None:
    if not url:
        return None
    stripped = url.strip()
    if stripped.startswith(("https://", "http://", "tel:")):
        return escape(stripped, quote=True)
    return None


def _wrap_html(
    *,
    lang: str,
    accent: str,
    badge: str,
    heading: str,
    body_html: str,
    cta_label: str | None = None,
    cta_url: str | None = None,
    show_112: bool = True,
    footer_note: str,
) -> str:
    safe_cta_url = _safe_url(cta_url)
    cta_block = ""
    if cta_label and safe_cta_url:
        cta_block = (
            f'<p style="margin:20px 0;">'
            f'<a href="{safe_cta_url}" '
            f'style="display:inline-block;background:{accent};color:#ffffff;text-decoration:none;'
            f'font-weight:700;padding:12px 20px;border-radius:8px;font-size:15px;">'
            f"{escape(cta_label)}</a></p>"
        )

    call_112_block = ""
    if show_112:
        call_label = {
            "en": "Call 112 (Emergency Services — India)",
            "hi": "112 पर कॉल करें (आपातकालीन सेवाएं — भारत)",
            "pa": "112 'ਤੇ ਕਾਲ ਕਰੋ (ਐਮਰਜੈਂਸੀ ਸੇਵਾਵਾਂ — ਭਾਰਤ)",
        }[lang]
        call_112_block = (
            '<div style="margin:20px 0 8px 0;padding:12px;border-radius:8px;'
            'background:#fef2f2;border:1px solid #fecaca;">'
            '<a href="tel:112" style="color:#b91c1c;font-weight:700;text-decoration:none;font-size:15px;">'
            f"{escape(call_label)}</a></div>"
        )

    # Zero external images or tracking pixels for recipient privacy and fast loading
    return (
        f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(heading)}</title></head>"
        '<body style="margin:0;padding:0;background:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Arial,sans-serif;color:#0f172a;">'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f1f5f9;padding:16px 8px;">'
        '<tr><td align="center">'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;background:#ffffff;border-radius:12px;overflow:hidden;border:1px solid #e2e8f0;">'
        f'<tr><td style="background:{accent};color:#ffffff;padding:16px 24px;">'
        f'<div style="font-size:11px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;opacity:0.9;">{escape(badge)}</div>'
        f'<h1 style="margin:6px 0 0 0;font-size:20px;line-height:1.3;">{escape(heading)}</h1>'
        "</td></tr>"
        '<tr><td style="padding:24px;font-size:15px;line-height:1.55;">'
        f"{body_html}{cta_block}{call_112_block}"
        f'<hr style="border:none;border-top:1px solid #e2e8f0;margin:24px 0 12px 0;">'
        f'<p style="margin:0;font-size:12px;color:#64748b;line-height:1.45;">{escape(footer_note)}</p>'
        "</td></tr></table></td></tr></table></body></html>"
    )


def _footer(lang: str) -> str:
    return {
        "en": "Sent by SafeHer transactional safety infrastructure (never from a personal Gmail account). SafeHer is not a substitute for official emergency services (112).",
        "hi": "यह संदेश SafeHer की सुरक्षित ट्रांसैक्शनल ईमेल प्रणाली से भेजा गया है (किसी व्यक्तिगत Gmail खाते से नहीं)। SafeHer आधिकारिक आपातकालीन सेवाओं (112) का विकल्प नहीं है।",
        "pa": "ਇਹ ਸੁਨੇਹਾ SafeHer ਦੀ ਸੁਰੱਖਿਅਤ ਟ੍ਰਾਂਜ਼ੈਕਸ਼ਨਲ ਈਮੇਲ ਪ੍ਰਣਾਲੀ ਰਾਹੀਂ ਭੇਜਿਆ ਗਿਆ ਹੈ (ਕਿਸੇ ਨਿੱਜੀ Gmail ਖਾਤੇ ਤੋਂ ਨਹੀਂ)। SafeHer ਅਧਿਕਾਰਤ ਐਮਰਜੈਂਸੀ ਸੇਵਾਵਾਂ (112) ਦਾ ਬਦਲ ਨਹੀਂ ਹੈ।",
    }[lang]


def render_email_template(
    template_key: str,
    context: dict[str, Any],
    language: str | None = "en",
) -> RenderedEmail:
    """
    Renders a responsive, XSS-safe, privacy-preserving multipart email in EN, HI, or PA.
    Falls back cleanly to English if an unsupported language code is requested.
    """
    lang = _normalize_lang(language)
    footer = _footer(lang)

    if template_key == "sos_alert":
        raw_name = str(context.get("user_name") or "A SafeHer user")
        loc_time = _esc(context.get("location_timestamp"), "Unknown")
        accuracy = context.get("accuracy_meters")
        acc_str = f" (±{int(accuracy)}m)" if accuracy is not None else ""
        maps_url = _safe_url(context.get("maps_url"))
        track_url = _safe_url(context.get("tracking_url"))
        ack_url = _safe_url(context.get("ack_url"))
        is_stale = bool(context.get("is_stale"))

        stale_note = {
            "en": "Note: This location may be stale and is NOT guaranteed live." if is_stale else "Location recorded at the time shown below.",
            "hi": "ध्यान दें: यह स्थान पुराना हो सकता है और लाइव होने की गारंटी नहीं है।" if is_stale else "नीचे दिए गए समय पर स्थान दर्ज किया गया।",
            "pa": "ਧਿਆਨ ਦਿਓ: ਇਹ ਟਿਕਾਣਾ ਪੁਰਾਣਾ ਹੋ ਸਕਦਾ ਹੈ ਅਤੇ ਲਾਈਵ ਹੋਣ ਦੀ ਗਾਰੰਟੀ ਨਹੀਂ ਹੈ।" if is_stale else "ਹੇਠਾਂ ਦਿੱਤੇ ਸਮੇਂ 'ਤੇ ਟਿਕਾਣਾ ਦਰਜ ਕੀਤਾ ਗਿਆ।",
        }[lang]

        copy = {
            "en": (f"URGENT: SafeHer SOS Alert — {raw_name}", "Emergency SOS", f"{raw_name} triggered an SOS alert", "Acknowledge Alert"),
            "hi": (f"अत्यावश्यक: SafeHer SOS अलर्ट — {raw_name}", "आपातकालीन SOS", f"{raw_name} ने SOS अलर्ट शुरू किया है", "अलर्ट की पुष्टि करें"),
            "pa": (f"ਜ਼ਰੂਰੀ: SafeHer SOS ਅਲਰਟ — {raw_name}", "ਐਮਰਜੈਂਸੀ SOS", f"{raw_name} ਨੇ SOS ਅਲਰਟ ਸ਼ੁਰੂ ਕੀਤਾ ਹੈ", "ਅਲਰਟ ਦੀ ਪੁਸ਼ਟੀ ਕਰੋ"),
        }[lang]

        loc_lines = f"<p><strong>Recorded:</strong> {loc_time}{escape(acc_str)}<br>{escape(stale_note)}</p>"

        # Optional voluntary person & family emergency contact details (HTML-escaped)
        person_bits: list[str] = []
        person_text_bits: list[str] = []
        if context.get("user_phone"):
            person_bits.append(f"<strong>Phone:</strong> {_esc(context.get('user_phone'))}")
            person_text_bits.append(f"Phone: {context.get('user_phone')}")
        if context.get("blood_group"):
            person_bits.append(f"<strong>Blood Group:</strong> {_esc(context.get('blood_group'))}")
            person_text_bits.append(f"Blood Group: {context.get('blood_group')}")
        if context.get("emergency_notes"):
            person_bits.append(f"<strong>Medical / Safety Notes:</strong> {_esc(context.get('emergency_notes'))}")
            person_text_bits.append(f"Medical / Safety Notes: {context.get('emergency_notes')}")
        if person_bits:
            loc_lines += (
                '<div style="margin:12px 0;padding:12px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0;font-size:13px;">'
                f'<div style="font-weight:700;margin-bottom:4px;color:#0f172a;">Person Info</div>'
                f"{'<br>'.join(person_bits)}</div>"
            )

        family_contacts = context.get("family_contacts") or []
        family_text_lines: list[str] = []
        if family_contacts:
            rows_html = []
            for fc in family_contacts:
                cname = _esc(fc.get("name"), "Contact")
                crel = _esc(fc.get("relationship"), "")
                cphone = _esc(fc.get("phone_number"), "")
                cemail = _esc(fc.get("email"), "")
                meta = ", ".join(p for p in (crel, cphone, cemail) if p)
                rows_html.append(f'<li style="margin:3px 0;"><strong>{cname}</strong>{f" — {meta}" if meta else ""}</li>')
                family_text_lines.append(
                    f"- {fc.get('name') or 'Contact'} ({fc.get('relationship') or ''}): {fc.get('phone_number') or ''} {fc.get('email') or ''}".strip()
                )
            loc_lines += (
                '<div style="margin:12px 0;padding:12px;border-radius:8px;background:#f8fafc;border:1px solid #e2e8f0;font-size:13px;">'
                '<div style="font-weight:700;margin-bottom:4px;color:#0f172a;">Family / Emergency Contacts</div>'
                f'<ul style="margin:0;padding-left:18px;">{"".join(rows_html)}</ul></div>'
            )

        if maps_url:
            loc_lines += f'<p><a href="{maps_url}" style="color:#0369a1;">Open last known coordinates on map</a></p>'
        if track_url:
            loc_lines += f'<p><a href="{track_url}" style="color:#0369a1;">Open SafeHer live tracking page</a></p>'

        html = _wrap_html(
            lang=lang,
            accent="#dc2626",
            badge=copy[1],
            heading=copy[2],
            body_html=loc_lines,
            cta_label=copy[3] if ack_url else None,
            cta_url=context.get("ack_url"),
            show_112=True,
            footer_note=footer,
        )
        extra_text = ""
        if person_text_bits:
            extra_text += "\nPerson Info:\n" + "\n".join(person_text_bits) + "\n"
        if family_text_lines:
            extra_text += "\nFamily / Emergency Contacts:\n" + "\n".join(family_text_lines) + "\n"
        text = (
            f"{copy[0]}\n"
            f"Recorded: {context.get('location_timestamp') or 'Unknown'}{acc_str}\n"
            f"{stale_note}\n"
            f"{extra_text}"
            f"Map: {context.get('maps_url') if maps_url else 'Unavailable'}\n"
            f"Tracking: {context.get('tracking_url') if track_url else 'Unavailable'}\n"
            f"Acknowledge: {context.get('ack_url') if ack_url else 'Unavailable'}\n"
            f"Emergency (India): Call 112"
        )
        return RenderedEmail("sos_alert", lang, copy[0], html, text)

    if template_key == "sos_safe_update":
        raw_name = str(context.get("user_name") or "A SafeHer user")
        notes = _esc(context.get("notes"), "No additional note provided.")
        raw_notes = str(context.get("notes") or "No additional note provided.")
        outcome = str(context.get("outcome") or "marked_safe")
        ts = _esc(context.get("timestamp"), "Unknown")
        inc_id = _esc(context.get("incident_id"), "N/A")
        is_cancelled = outcome == "cancelled"

        copy = {
            "en": (
                f"SafeHer Update: {raw_name} cancelled active SOS" if is_cancelled else f"SafeHer Update: {raw_name} marked SAFE",
                "SOS Cancelled" if is_cancelled else "User Marked Safe",
                f"{raw_name} cancelled the active SOS" if is_cancelled else f"{raw_name} confirmed they are SAFE",
                f"<p><strong>Status:</strong> {'Cancelled (false alarm / resolved)' if is_cancelled else 'Resolved — user marked I am Safe'}</p>"
                f"<p><strong>Incident ID:</strong> {inc_id}<br><strong>Updated at:</strong> {ts}<br><strong>Note:</strong> {notes}</p>"
                "<p>If anything seems unusual, please still check in with them directly.</p>",
            ),
            "hi": (
                f"SafeHer अपडेट: {raw_name} ने सक्रिय SOS रद्द किया" if is_cancelled else f"SafeHer अपडेट: {raw_name} सुरक्षित हैं",
                "SOS रद्द" if is_cancelled else "उपयोगकर्ता सुरक्षित",
                f"{raw_name} ने सक्रिय SOS रद्द किया" if is_cancelled else f"{raw_name} ने सुरक्षित होने की पुष्टि की",
                f"<p><strong>घटना आईडी:</strong> {inc_id}<br><strong>समय:</strong> {ts}<br><strong>नोट:</strong> {notes}</p>",
            ),
            "pa": (
                f"SafeHer ਅੱਪਡੇਟ: {raw_name} ਨੇ SOS ਰੱਦ ਕੀਤਾ" if is_cancelled else f"SafeHer ਅੱਪਡੇਟ: {raw_name} ਸੁਰੱਖਿਅਤ ਹਨ",
                "SOS ਰੱਦ" if is_cancelled else "ਵਰਤੋਂਕਾਰ ਸੁਰੱਖਿਅਤ",
                f"{raw_name} ਨੇ SOS ਰੱਦ ਕੀਤਾ" if is_cancelled else f"{raw_name} ਨੇ ਸੁਰੱਖਿਅਤ ਹੋਣ ਦੀ ਪੁਸ਼ਟੀ ਕੀਤੀ",
                f"<p><strong>ਘਟਨਾ ਆਈਡੀ:</strong> {inc_id}<br><strong>ਸਮਾਂ:</strong> {ts}<br><strong>ਨੋਟ:</strong> {notes}</p>",
            ),
        }[lang]
        html = _wrap_html(
            lang=lang,
            accent="#059669",
            badge=copy[1],
            heading=copy[2],
            body_html=copy[3],
            show_112=False,
            footer_note=footer,
        )
        text = (
            f"{copy[0]}\n"
            f"Incident ID: {context.get('incident_id') or 'N/A'}\n"
            f"Updated at: {context.get('timestamp') or 'Unknown'}\n"
            f"Note: {raw_notes}\n"
            "If anything seems unusual, please check in with them directly."
        )
        return RenderedEmail("sos_safe_update", lang, copy[0], html, text)

    if template_key == "journey_missed_checkin":
        raw_title = str(context.get("journey_title") or "Journey")
        title = _esc(raw_title)
        dest = _esc(context.get("destination_label"), "unspecified destination")
        loc_note_html = ""
        loc_note_text = ""
        if context.get("maps_url"):
            safe_map = _safe_url(context.get("maps_url"))
            ts = _esc(context.get("last_location_at"), "unknown")
            if safe_map:
                loc_note_html = (
                    f'<p><strong>Last known location (NOT guaranteed live; recorded {ts}):</strong> '
                    f'<a href="{safe_map}" style="color:#0369a1;">View on map</a></p>'
                )
            loc_note_text = f"\nLast known location (NOT guaranteed live; {context.get('last_location_at') or 'unknown'}): {context.get('maps_url')}"

        copy = {
            "en": (
                f"SafeHer Check-In Warning: {raw_title}",
                "Missed Check-In Warning",
                f"Missed check-in on '{raw_title}'",
                f"<p>No check-in was received for journey <strong>{title}</strong> (destination: {dest}).</p>"
                "<p><strong>This is a warning signal, not proof of an emergency.</strong> Please try contacting them directly.</p>",
                "This is a warning signal, not proof of an emergency.",
            ),
            "hi": (
                f"SafeHer चेक-इन चेतावनी: {raw_title}",
                "चेक-इन छूट गया",
                f"यात्रा '{raw_title}' पर चेक-इन छूट गया",
                f"<p>यात्रा <strong>{title}</strong> (गंतव्य: {dest}) के लिए चेक-इन प्राप्त नहीं हुआ।</p>"
                "<p><strong>यह केवल एक चेतावनी संकेत है, आपातकाल का प्रमाण नहीं है।</strong> कृपया उनसे सीधे संपर्क करें।</p>",
                "यह केवल एक चेतावनी संकेत है, आपातकाल का प्रमाण नहीं है।",
            ),
            "pa": (
                f"SafeHer ਚੈੱਕ-ਇਨ ਚੇਤਾਵਨੀ: {raw_title}",
                "ਚੈੱਕ-ਇਨ ਖੁੰਝ ਗਿਆ",
                f"ਸਫ਼ਰ '{raw_title}' 'ਤੇ ਚੈੱਕ-ਇਨ ਖੁੰਝ ਗਿਆ",
                f"<p>ਸਫ਼ਰ <strong>{title}</strong> (ਮੰਜ਼ਿਲ: {dest}) ਲਈ ਚੈੱਕ-ਇਨ ਪ੍ਰਾਪਤ ਨਹੀਂ ਹੋਇਆ।</p>"
                "<p><strong>ਇਹ ਸਿਰਫ਼ ਇੱਕ ਚੇਤਾਵਨੀ ਸੰਕੇਤ ਹੈ, ਐਮਰਜੈਂਸੀ ਦਾ ਸਬੂਤ ਨਹੀਂ ਹੈ।</strong> ਕਿਰਪਾ ਕਰਕੇ ਉਨ੍ਹਾਂ ਨਾਲ ਸਿੱਧਾ ਸੰਪਰਕ ਕਰੋ।</p>",
                "ਇਹ ਸਿਰਫ਼ ਇੱਕ ਚੇਤਾਵਨੀ ਸੰਕੇਤ ਹੈ, ਐਮਰਜੈਂਸੀ ਦਾ ਸਬੂਤ ਨਹੀਂ ਹੈ।",
            ),
        }[lang]

        html = _wrap_html(
            lang=lang,
            accent="#d97706",
            badge=copy[1],
            heading=copy[2],
            body_html=copy[3] + loc_note_html,
            show_112=True,
            footer_note=footer,
        )
        text = f"{copy[0]}\nDestination: {context.get('destination_label') or 'unspecified'}\n{copy[4]}{loc_note_text}\nIf unreachable, call 112."
        return RenderedEmail("journey_missed_checkin", lang, copy[0], html, text)

    if template_key == "safety_timer_expired":
        raw_label = str(context.get("timer_label") or "Safety Timer")
        label = _esc(raw_label)
        copy = {
            "en": (
                f"SafeHer Timer Warning: {raw_label}",
                "Safety Timer Expired",
                f"Safety timer '{raw_label}' expired",
                f"<p>The safety timer <strong>{label}</strong> expired without safe confirmation.</p>"
                "<p><strong>This is a warning signal, not proof of an emergency.</strong> Please check on them or call 112 if unreachable.</p>",
                "This is a warning signal, not proof of an emergency.",
            ),
            "hi": (
                f"SafeHer टाइमर चेतावनी: {raw_label}",
                "सुरक्षा टाइमर समाप्त",
                f"सुरक्षा टाइमर '{raw_label}' समाप्त हुआ",
                f"<p>सुरक्षा टाइमर <strong>{label}</strong> बिना पुष्टि के समाप्त हो गया।</p>"
                "<p><strong>यह केवल एक चेतावनी संकेत है, आपातकाल का प्रमाण नहीं है।</strong> कृपया उनकी स्थिति की जाँच करें।</p>",
                "यह केवल एक चेतावनी संकेत है, आपातकाल का प्रमाण नहीं है।",
            ),
            "pa": (
                f"SafeHer ਟਾਈਮਰ ਚੇਤਾਵਨੀ: {raw_label}",
                "ਸੁਰੱਖਿਆ ਟਾਈਮਰ ਸਮਾਪਤ",
                f"ਸੁਰੱਖਿਆ ਟਾਈਮਰ '{raw_label}' ਸਮਾਪਤ ਹੋਇਆ",
                f"<p>ਸੁਰੱਖਿਆ ਟਾਈਮਰ <strong>{label}</strong> ਬਿਨਾਂ ਪੁਸ਼ਟੀ ਦੇ ਸਮਾਪਤ ਹੋ ਗਿਆ।</p>"
                "<p><strong>ਇਹ ਸਿਰਫ਼ ਇੱਕ ਚੇਤਾਵਨੀ ਸੰਕੇਤ ਹੈ, ਐਮਰਜੈਂਸੀ ਦਾ ਸਬੂਤ ਨਹੀਂ ਹੈ।</strong> ਕਿਰਪਾ ਕਰਕੇ ਉਨ੍ਹਾਂ ਦਾ ਹਾਲ-ਚਾਲ ਪੁੱਛੋ।</p>",
                "ਇਹ ਸਿਰਫ਼ ਇੱਕ ਚੇਤਾਵਨੀ ਸੰਕੇਤ ਹੈ, ਐਮਰਜੈਂਸੀ ਦਾ ਸਬੂਤ ਨਹੀਂ ਹੈ।",
            ),
        }[lang]
        html = _wrap_html(
            lang=lang,
            accent="#d97706",
            badge=copy[1],
            heading=copy[2],
            body_html=copy[3],
            show_112=True,
            footer_note=footer,
        )
        text = f"{copy[0]}\n{copy[4]}\nPlease check on them or call 112 if unreachable."
        return RenderedEmail("safety_timer_expired", lang, copy[0], html, text)

    if template_key == "contact_verification":
        inviter = _esc(context.get("inviter_name"), "A SafeHer user")
        raw_inviter = str(context.get("inviter_name") or "A SafeHer user")
        expires = _esc(context.get("expires_in"), "24 hours")
        copy = {
            "en": (
                f"SafeHer: Trusted Contact Request from {raw_inviter}",
                "Trusted Contact Request",
                "Confirm or decline contact nomination",
                f"<p><strong>{inviter}</strong> nominated you as a trusted emergency contact on SafeHer. This link expires in <strong>{expires}</strong>.</p>"
                "<p>If you did not expect this request, you may safely ignore or decline it.</p>",
                "Review Request",
            ),
            "hi": (
                f"SafeHer: {raw_inviter} की ओर से विश्वसनीय संपर्क अनुरोध",
                "विश्वसनीय संपर्क अनुरोध",
                "अनुरोध स्वीकार या अस्वीकार करें",
                f"<p><strong>{inviter}</strong> ने आपको SafeHer पर विश्वसनीय आपातकालीन संपर्क के रूप में नामित किया है। यह लिंक <strong>{expires}</strong> में समाप्त हो जाएगा।</p>",
                "अनुरोध देखें",
            ),
            "pa": (
                f"SafeHer: {raw_inviter} ਵੱਲੋਂ ਭਰੋਸੇਮੰਦ ਸੰਪਰਕ ਬੇਨਤੀ",
                "ਭਰੋਸੇਮੰਦ ਸੰਪਰਕ ਬੇਨਤੀ",
                "ਬੇਨਤੀ ਸਵੀਕਾਰ ਜਾਂ ਅਸਵੀਕਾਰ ਕਰੋ",
                f"<p><strong>{inviter}</strong> ਨੇ ਤੁਹਾਨੂੰ SafeHer 'ਤੇ ਭਰੋਸੇਮੰਦ ਐਮਰਜੈਂਸੀ ਸੰਪਰਕ ਵਜੋਂ ਨਾਮਜ਼ਦ ਕੀਤਾ ਹੈ। ਇਹ ਲਿੰਕ <strong>{expires}</strong> ਵਿੱਚ ਸਮਾਪਤ ਹੋ ਜਾਵੇਗਾ।</p>",
                "ਬੇਨਤੀ ਵੇਖੋ",
            ),
        }[lang]
        html = _wrap_html(
            lang=lang,
            accent="#4f46e5",
            badge=copy[1],
            heading=copy[2],
            body_html=copy[3],
            cta_label=copy[4],
            cta_url=context.get("verify_url"),
            show_112=False,
            footer_note=footer,
        )
        text = f"{copy[0]}\nLink (expires in {context.get('expires_in') or '24 hours'}): {context.get('verify_url') or ''}"
        return RenderedEmail("contact_verification", lang, copy[0], html, text)

    if template_key == "auth_verification":
        expires = _esc(context.get("expires_in"), "30 minutes")
        copy = {
            "en": ("Verify your SafeHer email address", "Account Security", "Confirm your email", f"<p>Use the link below to verify your email address. It expires in <strong>{expires}</strong>.</p>", "Verify Email"),
            "hi": ("अपना SafeHer ईमेल सत्यापित करें", "खाता सुरक्षा", "अपना ईमेल सत्यापित करें", f"<p>अपना ईमेल सत्यापित करने के लिए नीचे दिए गए लिंक का उपयोग करें। यह <strong>{expires}</strong> में समाप्त होगा।</p>", "ईमेल सत्यापित करें"),
            "pa": ("ਆਪਣੀ SafeHer ਈਮੇਲ ਦੀ ਪੁਸ਼ਟੀ ਕਰੋ", "ਖਾਤਾ ਸੁਰੱਖਿਆ", "ਆਪਣੀ ਈਮੇਲ ਦੀ ਪੁਸ਼ਟੀ ਕਰੋ", f"<p>ਆਪਣੀ ਈਮੇਲ ਦੀ ਪੁਸ਼ਟੀ ਲਈ ਹੇਠਾਂ ਦਿੱਤੇ ਲਿੰਕ ਦੀ ਵਰਤੋਂ ਕਰੋ। ਇਹ <strong>{expires}</strong> ਵਿੱਚ ਸਮਾਪਤ ਹੋਵੇਗਾ।</p>", "ਈਮੇਲ ਪੁਸ਼ਟੀ ਕਰੋ"),
        }[lang]
        html = _wrap_html(
            lang=lang,
            accent="#0f172a",
            badge=copy[1],
            heading=copy[2],
            body_html=copy[3],
            cta_label=copy[4],
            cta_url=context.get("action_url"),
            show_112=False,
            footer_note=footer,
        )
        text = f"{copy[0]}\nLink (expires in {context.get('expires_in') or '30 minutes'}): {context.get('action_url') or ''}"
        return RenderedEmail("auth_verification", lang, copy[0], html, text)

    if template_key == "password_reset":
        expires = _esc(context.get("expires_in"), "15 minutes")
        copy = {
            "en": ("Reset your SafeHer password", "Account Security", "Password reset request", f"<p>A password reset was requested for your account. This link expires in <strong>{expires}</strong>. If you did not request this, ignore this email.</p>", "Reset Password"),
            "hi": ("अपना SafeHer पासवर्ड रीसेट करें", "खाता सुरक्षा", "पासवर्ड रीसेट अनुरोध", f"<p>आपके खाते के लिए पासवर्ड रीसेट का अनुरोध किया गया। यह लिंक <strong>{expires}</strong> में समाप्त होगा।</p>", "पासवर्ड रीसेट करें"),
            "pa": ("ਆਪਣਾ SafeHer ਪਾਸਵਰਡ ਰੀਸੈਟ ਕਰੋ", "ਖਾਤਾ ਸੁਰੱਖਿਆ", "ਪਾਸਵਰਡ ਰੀਸੈਟ ਬੇਨਤੀ", f"<p>ਤੁਹਾਡੇ ਖਾਤੇ ਲਈ ਪਾਸਵਰਡ ਰੀਸੈਟ ਦੀ ਬੇਨਤੀ ਕੀਤੀ ਗਈ ਹੈ। ਇਹ ਲਿੰਕ <strong>{expires}</strong> ਵਿੱਚ ਸਮਾਪਤ ਹੋਵੇਗਾ।</p>", "ਪਾਸਵਰਡ ਰੀਸੈਟ ਕਰੋ"),
        }[lang]
        html = _wrap_html(
            lang=lang,
            accent="#0f172a",
            badge=copy[1],
            heading=copy[2],
            body_html=copy[3],
            cta_label=copy[4],
            cta_url=context.get("action_url"),
            show_112=False,
            footer_note=footer,
        )
        text = f"{copy[0]}\nLink (expires in {context.get('expires_in') or '15 minutes'}): {context.get('action_url') or ''}"
        return RenderedEmail("password_reset", lang, copy[0], html, text)

    if template_key == "incident_confirmation":
        # Privacy by design: never include sensitive incident narrative or attachment content in email!
        ref_id = _esc(context.get("report_reference"), "N/A")
        copy = {
            "en": (
                "SafeHer: Private Incident Report Received",
                "Incident Receipt",
                "Your report has been saved privately",
                f"<p>Reference ID: <strong>{ref_id}</strong></p>"
                "<p>For your privacy, no report description or attachment details are included in this email. Sign in to SafeHer to review or delete your report.</p>",
            ),
            "hi": (
                "SafeHer: निजी घटना रिपोर्ट प्राप्त हुई",
                "रिपोर्ट रसीद",
                "आपकी रिपोर्ट निजी रूप से सहेजी गई है",
                f"<p>संदर्भ संख्या: <strong>{ref_id}</strong></p>"
                "<p>आपकी गोपनीयता के लिए, इस ईमेल में रिपोर्ट का विवरण शामिल नहीं किया गया है।</p>",
            ),
            "pa": (
                "SafeHer: ਨਿੱਜੀ ਘਟਨਾ ਰਿਪੋਰਟ ਪ੍ਰਾਪਤ ਹੋਈ",
                "ਰਿਪੋਰਟ ਰਸੀਦ",
                "ਤੁਹਾਡੀ ਰਿਪੋਰਟ ਨਿੱਜੀ ਤੌਰ 'ਤੇ ਸੰਭਾਲੀ ਗਈ ਹੈ",
                f"<p>ਹਵਾਲਾ ਨੰਬਰ: <strong>{ref_id}</strong></p>"
                "<p>ਤੁਹਾਡੀ ਗੋਪਨੀਯਤਾ ਲਈ, ਇਸ ਈਮੇਲ ਵਿੱਚ ਰਿਪੋਰਟ ਦਾ ਵੇਰਵਾ ਸ਼ਾਮਲ ਨਹੀਂ ਹੈ।</p>",
            ),
        }[lang]
        html = _wrap_html(
            lang=lang,
            accent="#0284c7",
            badge=copy[1],
            heading=copy[2],
            body_html=copy[3],
            show_112=True,
            footer_note=footer,
        )
        text = f"{copy[0]}\nReference ID: {context.get('report_reference') or 'N/A'}\nSign in to SafeHer to review or delete your private report."
        return RenderedEmail("incident_confirmation", lang, copy[0], html, text)

    raise ValueError(f"Unknown email template_key: '{template_key}'")
