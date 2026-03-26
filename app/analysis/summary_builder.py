from __future__ import annotations


def build_summary_text(
    *,
    final_bias: str,
    final_score: float,
    confidence_score: int,
    reliability_label: str,
    top_hawkish_bucket: str,
    top_dovish_bucket: str,
    event_adjustment_total: float,
    missing_mandatory_count: int,
    stale_mandatory_count: int,
) -> str:
    event_phrase = "no event adjustment"
    if event_adjustment_total > 0:
        event_phrase = f"event adjustment hawkish +{event_adjustment_total:.2f}"
    elif event_adjustment_total < 0:
        event_phrase = f"event adjustment dovish {event_adjustment_total:.2f}"

    reliability_phrase = f"confidence {confidence_score} ({reliability_label})"
    if confidence_score < 40:
        reliability_phrase = f"confidence {confidence_score} ({reliability_label}, LOW RELIABILITY)"

    return (
        f"Fed bias {final_bias} ({final_score:.2f}); {reliability_phrase}; "
        f"hawkish pressure led by {top_hawkish_bucket}, dovish pressure led by {top_dovish_bucket}; "
        f"{event_phrase}; missing_mandatory={missing_mandatory_count}, stale_mandatory={stale_mandatory_count}."
    )
