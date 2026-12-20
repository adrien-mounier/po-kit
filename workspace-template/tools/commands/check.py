"""check: verifies the whole register and its staleness, and writes the check report,
views/check-report.md, in the default language of settings.json. It uses no model.

It ends with a failure code when it finds at least one error, and with a success when it finds
warnings only. apply runs the same check after every write.
"""
from register import assert_register_committed, field
import records
import views


def run(r):
    assert_register_committed()
    check = records.write_check_report(r, views.get_labels(field(field(r.settings, 'languages'), 'default')))
    print(check['summary'])
    return 1 if check['errors'] else 0
