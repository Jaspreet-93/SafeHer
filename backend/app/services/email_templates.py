from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from html import escape
from typing import Any

SUPPORTED_EMAIL_LANGUAGES = ("en", "hi", "pa")
_IST = timezone(timedelta(hours=5, minutes=30))


def _format_incident_ref(incident_id: Any) -> tuple[str, str]:
    """Returns (short_ref, full_id) for crisp scanning on alerts and phone calls."""
    if not incident_id:
        return ("N/A", "N/A")
    full = str(incident_id).strip()
    if not full:
        return ("N/A", "N/A")
    short = f"#{full.split('-')[0].upper()}" if len(full) >= 8 else f"#{full.upper()}"
    return (short, full)


def _format_human_timestamp(raw_ts: Any) -> tuple[str, str]:
    """
    Formats an ISO timestamp into readable IST + concise UTC subtitle.
    Returns (primary_display, secondary_utc). Falls back gracefully on non-ISO input.
    """
    if not raw_ts:
        return ("Unknown", "")
    raw = str(raw_ts).strip()
    if not raw:
        return ("Unknown", "")
    try:
        iso_candidate = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
        dt = datetime.fromisoformat(iso_candidate)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt_utc = dt.astimezone(timezone.utc)
        dt_ist = dt.astimezone(_IST)
        # Cross-platform 12-hour format without relying on OS-specific %-d/%-I flags
        hour_12 = dt_ist.hour % 12 or 12
        am_pm = "AM" if dt_ist.hour < 12 else "PM"
        primary = f"{dt_ist.day} {dt_ist.strftime('%b %Y')}, {hour_12}:{dt_ist.strftime('%M')} {am_pm} IST"
        secondary = dt_utc.strftime("%H:%M UTC")
        return (primary, secondary)
    except ValueError:
        return (raw, "")


def _summary_card_html(rows: list[tuple[str, str]]) -> str:
    """Renders a mobile-first stacked key/value summary card (zero cramped 2-column wrapping)."""
    trs = []
    for idx, (label, value_html) in enumerate(rows):
        border_top = "border-top:1px solid #e2e8f0;" if idx > 0 else ""
        trs.append(
            f'<tr>'
            f'<td style="{border_top}padding:11px 16px;">'
            f'<div style="font-size:10px;font-weight:700;letter-spacing:0.07em;text-transform:uppercase;color:#64748b;margin-bottom:3px;">'
            f'{escape(label)}</div>'
            f'<div style="font-size:14px;line-height:1.45;color:#0f172a;word-break:break-word;">'
            f'{value_html}</div>'
            f'</td>'
            f'</tr>'
        )
    return (
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
        'style="margin:12px 0;background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;border-collapse:separate;overflow:hidden;">'
        f'{"".join(trs)}</table>'
    )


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
            '<div style="margin:14px 0 8px 0;">'
            f'<a href="{safe_cta_url}" '
            f'style="display:block;text-align:center;background:{accent};color:#ffffff;text-decoration:none;'
            'font-weight:700;padding:13px 18px;border-radius:10px;font-size:14px;letter-spacing:0.01em;">'
            f"{escape(cta_label)}</a></div>"
        )

    call_112_block = ""
    if show_112:
        call_label = {
            "en": "Call 112 · Emergency Services (India)",
            "hi": "112 पर कॉल करें · आपातकालीन सेवाएं",
            "pa": "112 'ਤੇ ਕਾਲ ਕਰੋ · ਐਮਰਜੈਂਸੀ ਸੇਵਾਵਾਂ",
        }[lang]
        call_112_block = (
            '<div style="margin:10px 0 6px 0;">'
            '<a href="tel:112" '
            'style="display:block;text-align:center;padding:13px 18px;border-radius:10px;'
            'background:#fef2f2;border:1px solid #fca5a5;color:#b91c1c;font-weight:800;'
            'text-decoration:none;font-size:14px;letter-spacing:0.01em;">'
            f"{escape(call_label)}</a></div>"
        )

    header_bg = (
        f"linear-gradient(135deg,{accent} 0%,#7f1d1d 100%)"
        if accent == "#dc2626"
        else f"linear-gradient(135deg,{accent} 0%,#065f46 100%)"
        if accent == "#059669"
        else f"linear-gradient(135deg,{accent} 0%,#92400e 100%)"
        if accent == "#d97706"
        else accent
    )

    # Zero external images or tracking pixels for recipient privacy and fast loading
    return (
        f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(heading)}</title></head>"
        '<body style="margin:0;padding:0;background:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,Arial,sans-serif;color:#0f172a;-webkit-font-smoothing:antialiased;">'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f1f5f9;padding:14px 10px;">'
        '<tr><td align="center">'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:520px;background:#ffffff;border-radius:16px;overflow:hidden;border:1px solid #e2e8f0;">'
        f'<tr><td style="background:{accent};background-image:{header_bg};color:#ffffff;padding:20px 20px 18px 20px;">'
        '<div style="display:inline-block;padding:3px 9px;border-radius:999px;background:rgba(255,255,255,0.2);'
        f'font-size:10px;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;color:#ffffff;">&#9679;&nbsp;{escape(badge)}</div>'
        f'<h1 style="margin:10px 0 0 0;font-size:21px;line-height:1.25;font-weight:800;letter-spacing:-0.01em;color:#ffffff;">{escape(heading)}</h1>'
        "</td></tr>"
        '<tr><td style="padding:16px 18px 20px 18px;font-size:14px;line-height:1.5;">'
        f"{body_html}{cta_block}{call_112_block}"
        '<div style="border-top:1px solid #e2e8f0;margin:18px 0 12px 0;"></div>'
        f'<p style="margin:0;font-size:11px;color:#64748b;line-height:1.5;">{escape(footer_note)}</p>'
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
        raw_loc_ts = context.get("location_timestamp")
        ts_primary, ts_utc = _format_human_timestamp(raw_loc_ts)
        ref_short, ref_full = _format_incident_ref(context.get("incident_id"))
        accuracy = context.get("accuracy_meters")
        acc_str = f"±{int(accuracy)}m" if accuracy is not None else ""
        acc_text_suffix = f" ({acc_str})" if acc_str else ""
        maps_url = _safe_url(context.get("maps_url"))
        track_url = _safe_url(context.get("tracking_url"))
        ack_url = _safe_url(context.get("ack_url"))
        is_stale = bool(context.get("is_stale"))

        stale_note = {
            "en": "Note: This location may be stale and is NOT guaranteed live." if is_stale else "Recorded at the time shown above.",
            "hi": "ध्यान दें: यह स्थान पुराना हो सकता है और लाइव होने की गारंटी नहीं है।" if is_stale else "ऊपर दिए गए समय पर स्थान दर्ज किया गया।",
            "pa": "ਧਿਆਨ ਦਿਓ: ਇਹ ਟਿਕਾਣਾ ਪੁਰਾਣਾ ਹੋ ਸਕਦਾ ਹੈ ਅਤੇ ਲਾਈਵ ਹੋਣ ਦੀ ਗਾਰੰਟੀ ਨਹੀਂ ਹੈ।" if is_stale else "ਉੱਪਰ ਦਿੱਤੇ ਸਮੇਂ 'ਤੇ ਟਿਕਾਣਾ ਦਰਜ ਕੀਤਾ ਗਿਆ।",
        }[lang]

        copy = {
            "en": (f"URGENT: SafeHer SOS Alert — {raw_name}", "Emergency SOS", f"{raw_name} triggered an SOS alert", "Acknowledge Alert"),
            "hi": (f"अत्यावश्यक: SafeHer SOS अलर्ट — {raw_name}", "आपातकालीन SOS", f"{raw_name} ने SOS अलर्ट शुरू किया है", "अलर्ट की पुष्टि करें"),
            "pa": (f"ਜ਼ਰੂਰੀ: SafeHer SOS ਅਲਰਟ — {raw_name}", "ਐਮਰਜੈਂਸੀ SOS", f"{raw_name} ਨੇ SOS ਅਲਰਟ ਸ਼ੁਰੂ ਕੀਤਾ ਹੈ", "ਅਲਰਟ ਦੀ ਪੁਸ਼ਟੀ ਕਰੋ"),
        }[lang]

        summary_rows: list[tuple[str, str]] = [
            ("Person", f'<strong style="font-size:15px;">{_esc(raw_name)}</strong>'),
        ]
        if ref_full != "N/A":
            summary_rows.append(
                (
                    "Incident Ref",
                    f'<strong style="font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:16px;letter-spacing:0.03em;">{escape(ref_short)}</strong>'
                    f'<div style="font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:11px;color:#64748b;margin-top:2px;word-break:break-all;">{escape(ref_full)}</div>',
                )
            )
        meta_parts = [p for p in (ts_utc, f"Accuracy {acc_str}" if acc_str else "") if p]
        summary_rows.append(
            (
                "Recorded",
                f'<strong style="font-size:15px;">{escape(ts_primary)}</strong>'
                + (
                    f'<div style="font-size:12px;color:#64748b;margin-top:2px;">{escape("  ·  ".join(meta_parts))}</div>'
                    if meta_parts
                    else ""
                ),
            )
        )
        loc_lines = _summary_card_html(summary_rows)
        if is_stale:
            loc_lines += (
                '<div style="margin:10px 0 12px 0;padding:10px 14px;border-radius:10px;'
                'background:#fffbeb;border:1px solid #fcd34d;font-size:12px;color:#92400e;">'
                f'<strong>Heads up:</strong> {escape(stale_note)}</div>'
            )

        # Optional voluntary person & family emergency contact details (HTML-escaped)
        person_rows: list[tuple[str, str]] = []
        person_text_bits: list[str] = []
        if context.get("user_phone"):
            raw_phone = str(context.get("user_phone"))
            tel_href = _safe_url(f"tel:{''.join(ch for ch in raw_phone if ch.isdigit() or ch == '+')}")
            phone_html = (
                f'<a href="{tel_href}" style="color:#0284c7;text-decoration:none;font-weight:700;">{escape(raw_phone)}</a>'
                if tel_href
                else f"<strong>{escape(raw_phone)}</strong>"
            )
            person_rows.append(("Phone", phone_html))
            person_text_bits.append(f"Phone: {raw_phone}")
        if context.get("blood_group"):
            person_rows.append(("Blood Group", f"<strong>{_esc(context.get('blood_group'))}</strong>"))
            person_text_bits.append(f"Blood Group: {context.get('blood_group')}")
        if context.get("emergency_notes"):
            person_rows.append(("Medical / Safety Notes", _esc(context.get("emergency_notes"))))
            person_text_bits.append(f"Medical / Safety Notes: {context.get('emergency_notes')}")
        if person_rows:
            loc_lines += _summary_card_html(person_rows)

        family_contacts = context.get("family_contacts") or []
        family_text_lines: list[str] = []
        if family_contacts:
            contact_cards: list[str] = []
            for idx, fc in enumerate(family_contacts):
                cname = _esc(fc.get("name"), "Contact")
                crel_raw = str(fc.get("relationship") or "").strip()
                crel_pill = (
                    f' <span style="display:inline-block;padding:1px 7px;border-radius:999px;font-size:10px;'
                    f'font-weight:700;text-transform:uppercase;letter-spacing:0.04em;background:#e2e8f0;color:#475569;vertical-align:middle;">{escape(crel_raw)}</span>'
                    if crel_raw
                    else ""
                )
                cphone_raw = str(fc.get("phone_number") or "").strip()
                cphone_html = ""
                if cphone_raw:
                    ctel = _safe_url(f"tel:{''.join(ch for ch in cphone_raw if ch.isdigit() or ch == '+')}")
                    cphone_html = (
                        f'<a href="{ctel}" style="color:#0284c7;text-decoration:none;font-weight:600;font-size:13px;">{escape(cphone_raw)}</a>'
                        if ctel
                        else f'<span style="font-size:13px;color:#334155;">{escape(cphone_raw)}</span>'
                    )
                cemail_raw = str(fc.get("email") or "").strip()
                cemail_html = (
                    f'<div style="font-size:12px;color:#64748b;margin-top:2px;word-break:break-all;">{escape(cemail_raw)}</div>'
                    if cemail_raw
                    else ""
                )
                divider = "border-top:1px solid #e2e8f0;margin-top:8px;padding-top:8px;" if idx > 0 else ""
                contact_cards.append(
                    f'<div style="{divider}">'
                    f'<div style="font-size:14px;font-weight:700;color:#0f172a;">{cname}{crel_pill}</div>'
                    + (f'<div style="margin-top:3px;">{cphone_html}</div>' if cphone_html else "")
                    + cemail_html
                    + "</div>"
                )
                family_text_lines.append(
                    f"- {fc.get('name') or 'Contact'} ({crel_raw}): {cphone_raw} {cemail_raw}".strip()
                )
            loc_lines += (
                '<div style="margin:12px 0;padding:12px 16px;border-radius:12px;background:#f8fafc;border:1px solid #e2e8f0;">'
                '<div style="font-size:10px;font-weight:700;letter-spacing:0.07em;text-transform:uppercase;color:#64748b;margin-bottom:8px;">Family / Emergency Contacts</div>'
                f'{"".join(contact_cards)}</div>'
            )

        if track_url or maps_url:
            btn_parts = []
            if track_url:
                btn_parts.append(
                    f'<a href="{track_url}" style="display:block;text-align:center;margin:8px 0;padding:13px 18px;'
                    'background:#0f172a;color:#ffffff;text-decoration:none;font-weight:700;font-size:14px;border-radius:10px;">'
                    'Open Live Tracking</a>'
                )
            if maps_url:
                btn_parts.append(
                    f'<a href="{maps_url}" style="display:block;text-align:center;margin:8px 0;padding:12px 18px;'
                    'background:#e0f2fe;color:#0369a1;text-decoration:none;font-weight:700;font-size:14px;border-radius:10px;border:1px solid #bae6fd;">'
                    'Open in Google Maps</a>'
                )
            loc_lines += f'<div style="margin:14px 0 6px 0;">{"".join(btn_parts)}</div>'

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
        ref_text = f"Incident Ref: {ref_short} ({ref_full})\n" if ref_full != "N/A" else ""
        ts_text = f"{ts_primary} ({ts_utc})" if ts_utc else ts_primary
        text = (
            f"{copy[0]}\n"
            f"{ref_text}"
            f"Recorded: {ts_text}{acc_text_suffix}\n"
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
        ts_primary, ts_utc = _format_human_timestamp(context.get("timestamp"))
        ref_short, ref_full = _format_incident_ref(context.get("incident_id"))
        is_cancelled = outcome == "cancelled"

        accent = "#d97706" if is_cancelled else "#059669"
        pill_bg = "#fef3c7" if is_cancelled else "#d1fae5"
        pill_fg = "#92400e" if is_cancelled else "#065f46"
        pill_border = "#fcd34d" if is_cancelled else "#6ee7b7"

        labels = {
            "en": (
                f"SafeHer Update: {raw_name} cancelled active SOS" if is_cancelled else f"SafeHer Update: {raw_name} marked SAFE",
                "SOS Cancelled" if is_cancelled else "User Marked Safe",
                f"{raw_name} cancelled the active SOS" if is_cancelled else f"{raw_name} confirmed they are SAFE",
                "CANCELLED · FALSE ALARM" if is_cancelled else "RESOLVED · MARKED SAFE",
                "Cancelled by user (no longer active)" if is_cancelled else "Resolved — user confirmed they are safe",
                ("Person", "Status", "Incident Ref", "Updated Time", "Note"),
                "If anything still seems unusual, please reach out to them directly by phone.",
            ),
            "hi": (
                f"SafeHer अपडेट: {raw_name} ने सक्रिय SOS रद्द किया" if is_cancelled else f"SafeHer अपडेट: {raw_name} सुरक्षित हैं",
                "SOS रद्द" if is_cancelled else "उपयोगकर्ता सुरक्षित",
                f"{raw_name} ने सक्रिय SOS रद्द किया" if is_cancelled else f"{raw_name} ने सुरक्षित होने की पुष्टि की",
                "रद्द · अलर्ट बंद" if is_cancelled else "सुरक्षित · समाप्त",
                "उपयोगकर्ता द्वारा रद्द किया गया" if is_cancelled else "समाप्त — उपयोगकर्ता ने सुरक्षित होने की पुष्टि की",
                ("व्यक्ति", "स्थिति", "घटना आईडी", "अपडेट समय", "नोट"),
                "यदि कुछ भी असामान्य लगे, तो कृपया उनसे सीधे फोन पर संपर्क करें।",
            ),
            "pa": (
                f"SafeHer ਅੱਪਡੇਟ: {raw_name} ਨੇ SOS ਰੱਦ ਕੀਤਾ" if is_cancelled else f"SafeHer ਅੱਪਡੇਟ: {raw_name} ਸੁਰੱਖਿਅਤ ਹਨ",
                "SOS ਰੱਦ" if is_cancelled else "ਵਰਤੋਂਕਾਰ ਸੁਰੱਖਿਅਤ",
                f"{raw_name} ਨੇ SOS ਰੱਦ ਕੀਤਾ" if is_cancelled else f"{raw_name} ਨੇ ਸੁਰੱਖਿਅਤ ਹੋਣ ਦੀ ਪੁਸ਼ਟੀ ਕੀਤੀ",
                "ਰੱਦ · ਅਲਰਟ ਬੰਦ" if is_cancelled else "ਸੁਰੱਖਿਅਤ · ਸਮਾਪਤ",
                "ਵਰਤੋਂਕਾਰ ਵੱਲੋਂ ਰੱਦ ਕੀਤਾ ਗਿਆ" if is_cancelled else "ਸਮਾਪਤ — ਵਰਤੋਂਕਾਰ ਨੇ ਸੁਰੱਖਿਅਤ ਹੋਣ ਦੀ ਪੁਸ਼ਟੀ ਕੀਤੀ",
                ("ਵਿਅਕਤੀ", "ਸਥਿਤੀ", "ਘਟਨਾ ਆਈਡੀ", "ਅੱਪਡੇਟ ਸਮਾਂ", "ਨੋਟ"),
                "ਜੇ ਕੁਝ ਵੀ ਅਸਾਧਾਰਨ ਲੱਗੇ, ਤਾਂ ਕਿਰਪਾ ਕਰਕੇ ਉਨ੍ਹਾਂ ਨਾਲ ਸਿੱਧਾ ਫ਼ੋਨ 'ਤੇ ਸੰਪਰਕ ਕਰੋ।",
            ),
        }[lang]

        subj, badge, heading, pill_text, status_desc, row_labels, reassurance = labels
        ts_html = f"<strong>{escape(ts_primary)}</strong>" + (
            f'<br><span style="color:#64748b;font-size:12px;">{escape(ts_utc)}</span>' if ts_utc else ""
        )
        ref_html = (
            f'<strong style="font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:15px;letter-spacing:0.03em;">{escape(ref_short)}</strong>'
            + (
                f'<br><span style="font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:11px;color:#64748b;">{escape(ref_full)}</span>'
                if ref_full != "N/A"
                else ""
            )
        )
        body_html = (
            f'<div style="margin:0 0 14px 0;">'
            f'<span style="display:inline-block;padding:4px 10px;border-radius:999px;font-size:11px;font-weight:700;'
            f'letter-spacing:0.05em;background:{pill_bg};color:{pill_fg};border:1px solid {pill_border};">'
            f'{escape(pill_text)}</span></div>'
            + _summary_card_html(
                [
                    (row_labels[0], f"<strong>{_esc(raw_name)}</strong>"),
                    (row_labels[1], escape(status_desc)),
                    (row_labels[2], ref_html),
                    (row_labels[3], ts_html),
                    (row_labels[4], notes),
                ]
            )
            + '<div style="margin:14px 0 4px 0;padding:12px 14px;border-radius:8px;background:#f0fdf4;border:1px solid #bbf7d0;'
            f'font-size:13px;color:#166534;">{escape(reassurance)}</div>'
        )
        html = _wrap_html(
            lang=lang,
            accent=accent,
            badge=badge,
            heading=heading,
            body_html=body_html,
            show_112=False,
            footer_note=footer,
        )
        ts_text = f"{ts_primary} ({ts_utc})" if ts_utc else ts_primary
        text = (
            f"{subj}\n"
            f"Status: {status_desc}\n"
            f"Incident Ref: {ref_short} ({ref_full})\n"
            f"Updated Time: {ts_text}\n"
            f"Note: {raw_notes}\n\n"
            f"{reassurance}"
        )
        return RenderedEmail("sos_safe_update", lang, subj, html, text)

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

    if template_key == "location_share":
        raw_name = str(context.get("user_name") or "A SafeHer user")
        raw_label = str(context.get("label") or "Live Location Share")
        raw_msg = str(context.get("message") or "").strip()
        share_url = _safe_url(context.get("share_url"))
        raw_exp = context.get("expires_at")
        if raw_exp:
            exp_primary, exp_utc = _format_human_timestamp(raw_exp)
            exp_display = f"{exp_primary} ({exp_utc})" if exp_utc else exp_primary
            exp_html = f"<strong>{escape(exp_primary)}</strong>" + (
                f' <span style="color:#64748b;font-size:12px;">({escape(exp_utc)})</span>' if exp_utc else ""
            )
        else:
            exp_display = "Until manually stopped"
            exp_html = "<strong>Until manually stopped</strong>"

        raw_loc_ts = context.get("last_location_at")
        accuracy = context.get("accuracy_m")
        if raw_loc_ts:
            loc_primary, loc_utc = _format_human_timestamp(raw_loc_ts)
            acc_note = f" · ±{int(accuracy)}m" if accuracy is not None else ""
            loc_html = f"<strong>{escape(loc_primary)}</strong>{escape(acc_note)}" + (
                f'<div style="font-size:12px;color:#64748b;margin-top:2px;">{escape(loc_utc)}</div>' if loc_utc else ""
            )
            loc_text = f"{loc_primary}{acc_note}"
        else:
            loc_html = '<span style="color:#b45309;">Waiting for initial GPS fix</span>'
            loc_text = "Waiting for initial GPS fix"

        copy = {
            "en": (
                f"SafeHer Live Location: {raw_name} — {raw_label}",
                "Live Location Share",
                f"{raw_name} shared their live location",
                ("Session", "Expires", "Last Fix", "Message"),
                "Open Live Location",
            ),
            "hi": (
                f"SafeHer लाइव लोकेशन: {raw_name} — {raw_label}",
                "लाइव लोकेशन शेयर",
                f"{raw_name} ने अपनी लाइव लोकेशन साझा की",
                ("सत्र", "समाप्ति समय", "अंतिम स्थान", "संदेश"),
                "लाइव लोकेशन खोलें",
            ),
            "pa": (
                f"SafeHer ਲਾਈਵ ਲੋਕੇਸ਼ਨ: {raw_name} — {raw_label}",
                "ਲਾਈਵ ਲੋਕੇਸ਼ਨ ਸਾਂਝੀ",
                f"{raw_name} ਨੇ ਆਪਣੀ ਲਾਈਵ ਲੋਕੇਸ਼ਨ ਸਾਂਝੀ ਕੀਤੀ",
                ("ਸੈਸ਼ਨ", "ਮਿਆਦ", "ਆਖਰੀ ਟਿਕਾਣਾ", "ਸੁਨੇਹਾ"),
                "ਲਾਈਵ ਲੋਕੇਸ਼ਨ ਖੋਲ੍ਹੋ",
            ),
        }[lang]
        subj, badge, heading, row_labels, cta_text = copy

        rows: list[tuple[str, str]] = [
            (row_labels[0], f"<strong>{_esc(raw_label)}</strong>"),
            (row_labels[1], exp_html),
            (row_labels[2], loc_html),
        ]
        if raw_msg:
            rows.append(
                (
                    row_labels[3],
                    f'<div style="background:#ffffff;border-left:3px solid #0284c7;padding:8px 12px;border-radius:6px;color:#0f172a;">{escape(raw_msg)}</div>',
                )
            )
        body_html = _summary_card_html(rows)
        html = _wrap_html(
            lang=lang,
            accent="#0284c7",
            badge=badge,
            heading=heading,
            body_html=body_html,
            cta_label=cta_text if share_url else None,
            cta_url=context.get("share_url"),
            show_112=True,
            footer_note=footer,
        )
        msg_line = f"Message: {raw_msg}\n" if raw_msg else ""
        text = (
            f"{subj}\n"
            f"Expires: {exp_display}\n"
            f"Last Fix: {loc_text}\n"
            f"{msg_line}"
            f"Live Link: {context.get('share_url') if share_url else 'Unavailable'}\n"
            "Emergency (India): Call 112"
        )
        return RenderedEmail("location_share", lang, subj, html, text)

    raise ValueError(f"Unknown email template_key: '{template_key}'")
