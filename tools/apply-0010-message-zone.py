#!/usr/bin/env python3
"""Fork patch 0010 generator: Settings -> General -> "Message times": the time zone of the reply
times (0009). System (default), WIB (UTC+7), WITA (UTC+8), WIT (UTC+9), UTC. A chosen zone is
named next to the time ("14:52 WIB"). Fixed offsets (Indonesia has no daylight saving), so no
time-zone database is needed.

The choice lives in Settings (saved as `messageZone`) and is mirrored into one shared value in
opencode-i18n's date module, which the chat view reads.
Run from the upstream checkout root after 0001-0009. Anchors must match exactly once.
"""
import json
import sys

D = "packages/desktop/"


def edit(path, old, new, count=1):
    p = D + path
    s = open(p).read()
    if s.count(old) != count:
        sys.exit(f"{p}: expected {count} match(es) for:\n{old[:200]}")
    open(p, "w").write(s.replace(old, new))
    print("ok", p)


# 1. opencode-i18n: the shared zone and civil time at a fixed offset.
p = D + "crates/opencode-i18n/src/date.rs"
s = open(p).read().rstrip("\n")
s += r'''

/// Fork (Tornos): the zone reply times are shown in: `i32::MIN` = the system's, else seconds east of
/// UTC (Settings -> General -> Message times).
pub static TORNOS_ZONE: std::sync::atomic::AtomicI32 = std::sync::atomic::AtomicI32::new(i32::MIN);

/// Fork (Tornos): the chosen zone's offset (seconds east of UTC), or `None` for the system's.
pub fn tornos_zone() -> Option<i32> {
    let v = TORNOS_ZONE.load(std::sync::atomic::Ordering::Relaxed);
    (v != i32::MIN).then_some(v)
}

/// Fork (Tornos): the short name shown next to a time in `offset`'s zone.
pub fn tornos_zone_label(offset: i32) -> String {
    match offset {
        25_200 => "WIB".into(),
        28_800 => "WITA".into(),
        32_400 => "WIT".into(),
        0 => "UTC".into(),
        o => format!("UTC{}{}", if o < 0 { '-' } else { '+' }, o.abs() / 3600),
    }
}

/// Fork (Tornos): the civil date and time at `ms` (Unix milliseconds) in a fixed `offset` zone.
pub fn moment_at(ms: i64, offset: i32) -> Moment {
    let secs = ms.div_euclid(1000) + i64::from(offset);
    let (days, rem) = (secs.div_euclid(86_400), secs.rem_euclid(86_400));
    // Howard Hinnant's civil_from_days.
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = (doy - (153 * mp + 2) / 5 + 1) as u32;
    let month = if mp < 10 { mp + 3 } else { mp - 9 } as u32;
    let year = (yoe + era * 400 + i64::from(month <= 2)) as i32;
    Moment { year, month, day, hour: (rem / 3600) as u32, minute: ((rem % 3600) / 60) as u32, offset }
}
'''
open(p, "w").write(s + "\n")
print("ok", p)

# 2. Settings: the choice, saved as messageZone, mirrored into TORNOS_ZONE.
edit("features/settings/src/prefs.rs",
     """    FollowUp { Queue => "queue", "settings.general.row.followUpBehavior.queue", Steer => "steer", "settings.general.row.followUpBehavior.steer" } default Steer""",
     """    FollowUp { Queue => "queue", "settings.general.row.followUpBehavior.queue", Steer => "steer", "settings.general.row.followUpBehavior.steer" } default Steer
}

choice! {
    /// Fork (Tornos): the zone of reply times.
    MessageZone { System => "system", "rune.tornos.messageZone.system", Wib => "wib", "rune.tornos.messageZone.wib", Wita => "wita", "rune.tornos.messageZone.wita", Wit => "wit", "rune.tornos.messageZone.wit", Utc => "utc", "rune.tornos.messageZone.utc" } default System
}

impl MessageZone {
    /// Seconds east of UTC, or `None` for the system's zone.
    pub fn offset(self) -> Option<i32> {
        match self {
            Self::System => None,
            Self::Wib => Some(25_200),
            Self::Wita => Some(28_800),
            Self::Wit => Some(32_400),
            Self::Utc => Some(0),
        }
    }

    /// Makes reply times use this zone.
    pub fn apply(self) {
        opencode_i18n::date::TORNOS_ZONE.store(self.offset().unwrap_or(i32::MIN), std::sync::atomic::Ordering::Relaxed);
    }""")
L = "features/settings/src/lib.rs"
edit(L, "    pub follow_up: FollowUp,\n", "    pub follow_up: FollowUp,\n    /// Fork (Tornos): the zone of reply times.\n    pub message_zone: crate::prefs::MessageZone,\n")
edit(L, "            follow_up: FollowUp::default(),\n", "            follow_up: FollowUp::default(),\n            message_zone: crate::prefs::MessageZone::default(),\n")
edit(L, """        m.insert("followUpBehavior".into(), json!(self.follow_up.name()));""",
     """        m.insert("followUpBehavior".into(), json!(self.follow_up.name()));
        m.insert("messageZone".into(), json!(self.message_zone.name()));""")
edit(L, """            follow_up: FollowUp::parse(v["followUpBehavior"].as_str()),""",
     """            follow_up: FollowUp::parse(v["followUpBehavior"].as_str()),
            message_zone: {
                let zone = crate::prefs::MessageZone::parse(v["messageZone"].as_str());
                zone.apply();
                zone
            },""")
edit("features/settings/src/pages/general.rs",
     """        .keywords("queue steer follow up")
        .omit_search_description(),""",
     """        .keywords("queue steer follow up")
        .omit_search_description(),
    // Fork (Tornos): the zone of reply times.
    gen_choice::<crate::prefs::MessageZone>("settings-message-zone", "settings-message-zone-select", key!("rune.tornos.messageZone.title"), RowDescription::Static(key!("rune.tornos.messageZone.description")), |s| s.message_zone.name(), |x, id| {
        x.message_zone = crate::prefs::MessageZone::parse(Some(id));
        x.message_zone.apply();
    })
    .keywords("time zone timezone wib wita wit utc message reply time clock"),""")

# 3. English texts (other languages fall back to English).
p = D + "crates/opencode-i18n/locales/rune/en.json"
s = open(p).read().rstrip()
assert s.endswith("}")
add = {
    "rune.tornos.messageZone.title": "Message times",
    "rune.tornos.messageZone.description": "The time zone of the time shown under each reply",
    "rune.tornos.messageZone.system": "System",
    "rune.tornos.messageZone.wib": "WIB (UTC+7)",
    "rune.tornos.messageZone.wita": "WITA (UTC+8)",
    "rune.tornos.messageZone.wit": "WIT (UTC+9)",
    "rune.tornos.messageZone.utc": "UTC",
}
s = s[:-1].rstrip() + ",\n" + ",\n".join(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in add.items()) + "\n}\n"
json.loads(s)
open(p, "w").write(s)
print("ok", p)

# 4. The reply footer (0009) uses the chosen zone, and redraws when it changes.
edit("crates/session-view/src/timeline/parts_ui.rs",
     """    facts.tps.map(f64::to_bits).hash(&mut h);
    h.finish()""",
     """    facts.tps.map(f64::to_bits).hash(&mut h);
    opencode_i18n::date::tornos_zone().hash(&mut h);
    h.finish()""")
edit("crates/session-view/src/timeline/parts_ui.rs",
     """        use opencode_i18n::date::{Style, format};
        let at = |ms: i64, style: Style| format(style, crate::turn_errors::moment(rune::LocalTime::at(ms)));
        let now = now_min.unwrap_or(0);
        let today = now > 0 && at(now, Style::MonthDayYear) == at(done, Style::MonthDayYear);
        let label = at(done, if today { Style::Time } else { Style::MonthDayTime });""",
     """        use opencode_i18n::date::{Style, format};
        let zone = opencode_i18n::date::tornos_zone();
        let at = |ms: i64, style: Style| match zone {
            Some(off) => format(style, opencode_i18n::date::moment_at(ms, off)),
            None => format(style, crate::turn_errors::moment(rune::LocalTime::at(ms))),
        };
        let now = now_min.unwrap_or(0);
        let today = now > 0 && at(now, Style::MonthDayYear) == at(done, Style::MonthDayYear);
        let mut label = at(done, if today { Style::Time } else { Style::MonthDayTime });
        if let Some(off) = zone {
            label.push(' ');
            label.push_str(&opencode_i18n::date::tornos_zone_label(off));
        }""")
