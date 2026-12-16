"""Generate standalone closed-pilot OpenAPI from the Classic input schema."""

import json
from pathlib import Path

src = (
    Path("kk_classic/report.schema.json")
    .read_text()
    .replace("#/$defs/", "#/components/schemas/")
)
defs = json.loads(src)["$defs"]


def obj(**props):
    return dict(
        type="object",
        additionalProperties=False,
        properties=props,
        required=list(props),
    )


def enum(*values):
    return dict(type="string", enum=list(values))


def arr(kind, n):
    return dict(type="array", items=kind, maxItems=n)


def ref(name):
    return {"$ref": "#/components/schemas/" + name}


def column(s):
    fields = s["items"]["properties"]
    return dict(
        obj(**{k: arr(v, s["maxItems"]) for k, v in fields.items()}),
        description="Equal lengths. Strictly increasing at_s offsets. Preserve nulls and all time coordinates.",
    )


g = defs["Graph"]["properties"]
for k in ("bag", "honey", "panel12h"):
    g[k] = column(g[k])
b = g["buffs"]["items"]["properties"]
b["samples"] = column(b["samples"])
defs["Report"]["properties"]["scene"] = enum("session", "reference", "partial")
defs["Report"]["required"].append("scene")
alerts = enum("bag_full", "planter_ready")
panels = enum("bag", "buffs", "effects", "planters", "stats", "session")
integer = {"type": "integer"}
boolean = {"type": "boolean"}
defs["Alert"] = obj(
    kind=enum("alert"),
    event=alerts,
    observed_at=integer,
    settings_rev=integer,
    previous={"const": False},
    current={"const": True},
)
defs["Preferences"] = obj(
    rev=integer,
    enabled=boolean,
    last_seen={"type": ["integer", "null"]},
    settings=obj(
        upload=boolean,
        auto=boolean,
        visible=arr(panels, 6),
        alerts=arr(alerts, 2),
        lang=enum("ru", "en"),
        quiet={
            "oneOf": [
                dict(arr(dict(integer, minimum=0, maximum=1439), 2), minItems=2),
                {"type": "null"},
            ]
        },
        tz={"type": "string"},
    ),
)
defs["Registry"] = obj(
    registry_rev={"const": 2},
    visible=arr(panels, 6),
    alerts=arr(alerts, 2),
    scenes=arr(defs["Report"]["properties"]["scene"], 3),
)


def media(schema):
    return {"application/json": {"schema": schema}}


def op(response, post=False):
    responses = {
        "202" if post else "200": dict(
            description="Accepted after commit" if post else "OK",
            content=media(response),
        )
    }
    for code in ("401", "403", "409", "413", "415", "422", "429", "503"):
        responses[code] = dict(
            description="Rejected", content=media(obj(error={"type": "string"}))
        )
        if code in ("429", "503"):
            responses[code]["headers"] = {
                "Retry-After": {"schema": integer, "required": True}
            }
    o = dict(responses=responses)
    if post:
        o["requestBody"] = dict(
            required=True, content=media({"oneOf": [ref("Report"), ref("Alert")]})
        )
    return {"post" if post else "get": o}


paths = {
    "/kk/stats": op(obj(status=enum("queued", "duplicate", "suppressed")), True),
    "/kk/stats/preferences": op(ref("Preferences")),
    "/kk/stats/registry": op(ref("Registry")),
}
spec = dict(
    openapi="3.1.0",
    info=dict(
        title="KK Backend · closed Statistics pilot",
        version="1.0.0-s1",
        description="Only exact synthetic scenes from kk.protocol.wire, shifted to observed_at. Max 524288 UTF-8 bytes uncompressed. Authorization scoped to one pilot profile. No remote settings writes.",
    ),
    paths=paths,
    security=[{"Pilot": []}],
    components=dict(
        schemas=defs, securitySchemes={"Pilot": dict(type="http", scheme="bearer")}
    ),
)
Path("docs/Statistics-S1.openapi.json").write_text(
    json.dumps(spec, indent=2, ensure_ascii=False) + "\n"
)
