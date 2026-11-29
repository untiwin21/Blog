"""Translate original timestamps to the exported lecture timeline."""

from math import isfinite


def build(kept, inserts):
    if not isinstance(inserts, list) or len(inserts) > 12:
        raise ValueError("At most 12 independent explanatory scenes are supported.")
    edits = []
    seen = set()
    for row in inserts:
        if not isinstance(row, dict) or set(row) - {"at", "seconds", "scene", "narration", "captions", "title", "evidence"}:
            raise ValueError("Invalid standalone scene.")
        at, seconds = row.get("at"), row.get("seconds")
        if (type(at) not in (int, float) or type(seconds) not in (int, float)
                or not isfinite(at) or not 2 <= seconds <= 90
                or not any(start + .08 <= at <= end - .08 for start, end in kept)
                or at in seen or "scene" not in row):
            raise ValueError("Standalone scenes must start in retained footage and last 2–90 seconds.")
        seen.add(at)
        edits.append(row)
    result = []
    output = 0.0
    for start, end in kept:
        cursor = start
        for row in sorted(edits, key=lambda item: item["at"]):
            at = row["at"]
            if start < at < end:
                if at - cursor < .08:
                    raise ValueError("Standalone scenes must not create sub-frame source segments.")
                result.append(source(cursor, at, output))
                output += at - cursor
                result.append({"mode": "insert", "anchor_source": at, "output_start": output,
                               "output_end": output + row["seconds"], "edit": row})
                output += row["seconds"]
                cursor = at
        result.append(source(cursor, end, output))
        output += end - cursor
    return result


def source(start, end, output):
    return {"mode": "source", "source_start": start, "source_end": end,
            "output_start": output, "output_end": output + end - start}


def positions(rows):
    return [(row["source_start"], row["source_end"], row["output_start"])
            for row in rows if row["mode"] == "source"]
