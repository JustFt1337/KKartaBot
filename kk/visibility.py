"""Small signed-in beta member cards. Never serialize an account snapshot."""
import re

from .protocol import require


def member_card(c, kkid):
    require(type(kkid) is str and re.fullmatch(r"[1-9][0-9]{8}", kkid), 404, "private")
    # Require explicit W1 opt-in. A Phase A public bit by itself is insufficient.
    row = c.execute(
        """SELECT u.uid,u.username,u.display,u.bio,u.avatar,u.public,
                  a.statistics,a.hives,a.collections
           FROM users u JOIN appearance a USING(uid)
           WHERE u.kkid=? AND u.state='active'""",
        (kkid,),
    ).fetchone()
    card = {}
    if row and row["public"]:
        card["profile"] = {k: row[k] for k in ("display", "username", "bio", "avatar")}
        card["profile"]["badges"] = [
            r[0] for r in c.execute("SELECT badge FROM badges WHERE uid=?", (row["uid"],))
        ]
    if row and row["statistics"]:
        # Share only an aggregate of opted-in beta reports. No pid, device,
        # Roblox identity, balance, times, Telegram or delivery metadata.
        card["statistics"] = {
            "reports": c.execute(
                """SELECT count(*) FROM profiles p JOIN latest l ON l.profile=p.pid
                   JOIN pilot s ON s.profile=p.pid AND s.owner=p.uid
                   WHERE p.uid=? AND p.active=1 AND json_extract(s.prefs,'$.upload')=1""",
                (row["uid"],),
            ).fetchone()[0]
        }
    # Hive drafts stay in-browser. There is no collections datasource in W1.
    require(card, 404, "private")
    return card
