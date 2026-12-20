import pytest

from assistant.grades import (
    GradeError,
    Subject,
    compute_average,
    format_number,
    mention_for,
    needed_grade,
    parse_grades,
)


def test_weighted_average():
    result = compute_average([Subject(15, 2), Subject(11, 3)])
    assert result.average == 12.6
    assert result.total_coef == 5
    assert result.total_points == 63
    assert result.passed and result.mention == "Assez bien"


def test_matches_the_original_script_output():
    # Mêmes totaux que le relevé produit par la première version : 338 points, coefficients 22, moyenne 15,36.
    subjects = [Subject(16, 4), Subject(15, 4), Subject(14, 4), Subject(16, 2),
                Subject(15, 2), Subject(17, 2), Subject(14, 2), Subject(17, 2)]
    result = compute_average(subjects)
    assert result.total_points == 338
    assert result.total_coef == 22
    assert result.average == 15.36
    assert result.subjects == 8


def test_failing_average():
    result = compute_average([Subject(8, 1), Subject(9.5, 1)])
    assert not result.passed and result.mention == "Insuffisant"


@pytest.mark.parametrize(
    "average,expected",
    [(9.99, "Insuffisant"), (10, "Passable"), (12, "Assez bien"), (14, "Bien"), (16, "Très bien")],
)
def test_mentions(average, expected):
    assert mention_for(average) == expected


def test_other_scale():
    result = compute_average([Subject(70, 1), Subject(90, 1)], scale=100)
    assert result.average == 80 and result.mention == "Très bien"


@pytest.mark.parametrize(
    "subjects",
    [[], [Subject(21, 1)], [Subject(-1, 1)], [Subject(12, 0)], [Subject(12, -2)], [Subject(10, 1)] * 41],
)
def test_invalid_input_is_rejected(subjects):
    with pytest.raises(GradeError):
        compute_average(subjects)


def test_needed_grade():
    subjects = [Subject(8, 2), Subject(9, 2)]  # 34 points, coef 4
    target = needed_grade(subjects, target=10, remaining_coef=2)
    assert target.needed == 13 and target.reachable and not target.already_secured


def test_needed_grade_out_of_reach_or_secured():
    assert not needed_grade([Subject(2, 6)], target=12, remaining_coef=1).reachable
    secured = needed_grade([Subject(18, 6)], target=10, remaining_coef=1)
    assert secured.already_secured and secured.needed == 0
    with pytest.raises(GradeError):
        needed_grade([Subject(10, 1)], target=10, remaining_coef=0)


def test_parse_grades_from_a_sentence():
    assert parse_grades("J'ai 15 coef 2 et 11,5 coefficient 3") == [Subject(15, 2), Subject(11.5, 3)]
    assert parse_grades("14/20 crédit 4 puis 9 (coef. 1,5)") == [Subject(14, 4), Subject(9, 1.5)]
    assert parse_grades("bonjour comment tu vas") == []


def test_format_number_is_french():
    assert format_number(15.5) == "15,5"
    assert format_number(12.0) == "12"
    assert format_number(15.36) == "15,36"
