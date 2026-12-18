#!/usr/bin/env python3
"""Fork patch 0009 generator: show when each reply finished, in its footer.

`Opus 5.5 Medium · 4s · 195.6 tok/s · 14:52` (today), `· Dec 17, 14:52` (earlier days); the
locale decides 24-hour or AM/PM. Hovering it shows the full date, as the duration's tooltip does.
Upstream already knows the time (the duration's tooltip): this only puts it on the line.
Run from the upstream checkout root after 0001-0008. Anchors must match exactly once.
"""
import sys

F = "packages/desktop/crates/session-view/src/timeline/parts_ui.rs"
s = open(F).read()
old = """    if let Some(tps) = facts.tps {
        items.push((
            opencode_i18n::t!(
                "ui.message.tokensPerSecond",
                value = opencode_i18n::fraction_digits(tps, 1, 1)
            ),
            false,
            None,
        ));
    }
    items
}"""
new = """    if let Some(tps) = facts.tps {
        items.push((
            opencode_i18n::t!(
                "ui.message.tokensPerSecond",
                value = opencode_i18n::fraction_digits(tps, 1, 1)
            ),
            false,
            None,
        ));
    }
    // Fork (Tornos): when the reply finished: the time today, the day and time before that.
    if let Some((done, _)) = facts.duration
        && done > 0
    {
        use opencode_i18n::date::{Style, format};
        let at = |ms: i64, style: Style| format(style, crate::turn_errors::moment(rune::LocalTime::at(ms)));
        let now = now_min.unwrap_or(0);
        let today = now > 0 && at(now, Style::MonthDayYear) == at(done, Style::MonthDayYear);
        let label = at(done, if today { Style::Time } else { Style::MonthDayTime });
        items.push((label, false, Some(sent_time_tooltip(done, now))));
    }
    items
}"""
if s.count(old) != 1:
    sys.exit(f"{F}: anchor not found exactly once")
open(F, "w").write(s.replace(old, new))
print("ok", F)
