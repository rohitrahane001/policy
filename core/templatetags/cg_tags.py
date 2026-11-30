from django import template

register = template.Library()


@register.filter
def inr(value):
    """Format a number in Indian style: 1250000 -> Rs. 12,50,000"""
    try:
        n = int(round(float(value)))
    except (TypeError, ValueError):
        return value
    neg, s = n < 0, str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return ("-" if neg else "") + "₹ " + s


@register.filter
def risk_class(score):
    try:
        score = int(score)
    except (TypeError, ValueError):
        return "none"
    if score >= 65:
        return "high"
    if score >= 35:
        return "medium"
    return "low"
