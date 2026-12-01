from scripts.real_scam_share import rate, real_scam_share


def test_worked_example_from_the_docstring():
    # 50 scams x 75% = 37.5 real warnings; 950 genuine x 25% = 237.5 false warnings; 37.5 / 275 = 13.6%
    assert round(real_scam_share(0.75, 0.25, 0.05), 3) == 0.136


def test_no_false_alarms_means_every_warning_is_real():
    assert real_scam_share(0.7, 0.0) == 1.0


def test_rate_reads_fractions():
    assert rate("15/20") == 0.75
