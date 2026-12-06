from pathlib import Path

import pytest

from lecture_transcriber_core.subjects import DEFAULT_COLOR, SubjectStore


@pytest.fixture
def store(tmp_path: Path) -> SubjectStore:
    return SubjectStore(tmp_path / "data" / "subjects.json")


def test_there_are_no_subjects_without_a_file(store: SubjectStore) -> None:
    assert store.subjects() == []


def test_a_new_subject_is_black_and_survives_a_reload(store: SubjectStore, tmp_path: Path) -> None:
    created = store.create("  Biology ")
    assert (created.name, created.color) == ("Biology", DEFAULT_COLOR)
    assert SubjectStore(tmp_path / "data" / "subjects.json").subjects() == [created]


def test_subjects_are_sorted_by_name(store: SubjectStore) -> None:
    store.create("beta")
    store.create("Alpha")
    assert [s.name for s in store.subjects()] == ["Alpha", "beta"]


def test_a_subject_can_be_renamed_and_lose_its_color(store: SubjectStore) -> None:
    subject = store.create("Maths")
    updated = store.update(subject.id, {"name": "Algebra", "color": None})
    assert (updated.name, updated.color) == ("Algebra", None)
    assert store.get(subject.id) == updated


def test_a_subject_can_keep_its_own_name_when_updated(store: SubjectStore) -> None:
    subject = store.create("Maths")
    assert store.update(subject.id, {"name": "MATHS"}).name == "MATHS"


@pytest.mark.parametrize("name", ["", "   "])
def test_a_name_cannot_be_empty(store: SubjectStore, name: str) -> None:
    with pytest.raises(ValueError, match="needs a name"):
        store.create(name)


def test_names_are_unique_ignoring_case(store: SubjectStore) -> None:
    store.create("Maths")
    with pytest.raises(ValueError, match="already a subject"):
        store.create("maths")


@pytest.mark.parametrize("color", ["red", "#fff", "#GGGGGG", "000000"])
def test_a_color_must_be_rrggbb(store: SubjectStore, color: str) -> None:
    with pytest.raises(ValueError, match="#RRGGBB"):
        store.create("Maths", color)


def test_a_subject_keeps_its_vocabulary_within_the_limit(store: SubjectStore) -> None:
    subject = store.create("AI")
    assert subject.vocabulary == ""
    store.update(subject.id, {"vocabulary": "overfitting, dataset"})
    assert store.get(subject.id).vocabulary == "overfitting, dataset"
    with pytest.raises(ValueError, match="at most 300 characters"):
        store.update(subject.id, {"vocabulary": "x" * 301})


def test_unknown_fields_and_ids_are_rejected(store: SubjectStore) -> None:
    subject = store.create("Maths")
    with pytest.raises(ValueError, match="unknown subject fields"):
        store.update(subject.id, {"size": 3})
    with pytest.raises(ValueError, match="unknown subject"):
        store.get("nope")


def test_a_subject_can_be_deleted(store: SubjectStore) -> None:
    subject = store.create("Maths")
    store.delete(subject.id)
    assert store.subjects() == []
    with pytest.raises(ValueError, match="unknown subject"):
        store.delete(subject.id)
