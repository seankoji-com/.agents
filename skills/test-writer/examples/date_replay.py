"""Replay a synthetic parser defect for well-formed dates with valid months."""
from calendar import monthrange


def fixed_limit(year, month):
    return monthrange(year, month)[1]


def faulty_limit(year, month):
    return 31


def accepts(value, day_limit):
    year, month, day = map(int, value.split('-'))
    return 1 <= day <= day_limit(year, month)


def check(stage, day_limit):
    failures = []
    for value, expected in (('2025-02-29', False), ('2025-02-28', True)):
        observed = accepts(value, day_limit)
        print(f'{stage} {value} expected={expected} observed={observed}')
        if observed != expected:
            failures.append(value)
    return failures


def main():
    before = check('before', faulty_limit)
    after = check('after', fixed_limit)
    restored = check('restored', faulty_limit)
    # Only the invalid date should fail, and only with the fault present.
    if (before, after, restored) != (['2025-02-29'], [], ['2025-02-29']):
        raise SystemExit('Unexpected failures or missed fault')


if __name__ == '__main__':
    main()
