"""Draw the held-out estimates on a common percentage scale."""

NAMES = {
    "reference": "Saved balance",
    "lock": "Lock only",
    "scan": "Scan only",
    "recompute": "Lock + scan",
}


def chart(study):
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 310" role="img" '
        'aria-label="Mean reduction in p95 latency and 95 percent intervals for four SQL paths">',
        '<rect width="900" height="310" rx="16" fill="#102d32"/>',
        '<g font-family="system-ui,sans-serif" fill="#f4faf8">',
        '<text x="28" y="40" font-size="21" font-weight="bold">How much did a second worker reduce p95 latency?</text>',
        '<text x="28" y="67" fill="#b0ced0">10 matched blocks per query · mean and 95% interval</text>',
    ]
    for tick in (-80, -40, 0, 15, 40, 80):
        x = 430 + tick * 3
        color = "#ffcb76" if tick == 15 else "#567377"
        parts.append(f'<path d="M{x} 92v170" stroke="{color}" stroke-dasharray="4 4"/>')
        parts.append(f'<text x="{x}" y="286" text-anchor="middle">{tick}%</text>')
    for i, (key, name) in enumerate(NAMES.items()):
        result = study["effects"][key]
        stats = result["after"]
        lo, mid, hi = [430 + 3 * stats[k] for k in ("lower", "average", "upper")]
        y = 116 + 42 * i
        parts.extend(
            [
                f'<text x="28" y="{y+5}">{name}</text>',
                f'<path d="M{lo} {y}H{hi}" stroke="#82ebcf" stroke-width="3"/>',
                f'<circle cx="{mid}" cy="{y}" r="6" fill="#82ebcf"/>',
                f'<text x="755" y="{y+5}" text-anchor="end">{stats["average"]:.2f}%</text>',
                f'<text x="774" y="{y+5}" fill="#b0ced0">{result["decision"]}</text>',
            ]
        )
    return "\n".join(parts + ["</g></svg>"]) + "\n"
