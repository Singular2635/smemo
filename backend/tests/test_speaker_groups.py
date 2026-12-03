"""Gruppierung und Glättung von Sprecher-Clustern (gleiche Stimme = gleiche Person)."""

from __future__ import annotations

import numpy as np

from app.engines.base import TranscriptSegment
from app.pipeline.speaker_groups import (
    ClusterDraft,
    SpeakerGroup,
    combine_embeddings,
    merge_drafts,
    smooth_groups,
)
from app.pipeline.speakers import AssignedSegment


def _draft(
    track_id: str,
    key: str,
    start: float,
    end: float,
    *,
    role: str = "system",
    embedding: np.ndarray | None = None,
) -> ClusterDraft:
    segment = TranscriptSegment(start=start, end=end, text="text")
    return ClusterDraft(
        track_id=track_id,
        role=role,
        key=key,
        assignments=[AssignedSegment(segment=segment, speaker=key)],
        embedding=embedding,
    )


def test_merge_similar_embeddings_to_one_person() -> None:
    first = _draft("t1", "S1", 0.0, 5.0, embedding=np.array([1.0, 0.0, 0.0], dtype=np.float32))
    second = _draft("t1", "S2", 5.0, 10.0, embedding=np.array([0.98, 0.02, 0.0], dtype=np.float32))
    other = _draft("t1", "S3", 10.0, 15.0, embedding=np.array([0.0, 1.0, 0.0], dtype=np.float32))

    groups = merge_drafts([first, second, other], threshold=0.9)

    assert len(groups) == 2
    sizes = sorted(len(group.drafts) for group in groups)
    assert sizes == [1, 2]


def test_merge_across_tracks() -> None:
    left = _draft("t1", "S1", 0.0, 5.0, embedding=np.array([1.0, 0.0], dtype=np.float32))
    right = _draft("t2", "S1", 0.0, 5.0, embedding=np.array([1.0, 0.0], dtype=np.float32))

    groups = merge_drafts([left, right], threshold=0.8)

    assert len(groups) == 1
    assert groups[0].track_ids == {"t1", "t2"}


def test_merge_does_not_mix_owner_with_remote() -> None:
    owner = _draft(
        "mic", "S1", 0.0, 5.0, role="microphone", embedding=np.ones(3, dtype=np.float32)
    )
    remote = _draft("sys", "S1", 0.0, 5.0, role="system", embedding=np.ones(3, dtype=np.float32))

    groups = merge_drafts([owner, remote], threshold=0.1)

    assert len(groups) == 2
    assert any(group.is_owner for group in groups)


def test_merge_requires_embeddings() -> None:
    first = _draft("t1", "S1", 0.0, 5.0)
    second = _draft("t1", "S2", 5.0, 10.0)

    assert len(merge_drafts([first, second], threshold=0.5)) == 2


def test_smooth_short_cluster_into_neighbour() -> None:
    main = _draft("t1", "S1", 0.0, 10.0, embedding=np.array([1.0, 0.0], dtype=np.float32))
    short = _draft("t1", "S2", 10.2, 10.8, embedding=np.array([0.0, 1.0], dtype=np.float32))
    groups = [SpeakerGroup(drafts=[main]), SpeakerGroup(drafts=[short])]

    smoothed = smooth_groups(groups, min_duration_ms=800)

    assert len(smoothed) == 1
    assert len(smoothed[0].assignments) == 2


def test_smooth_keeps_only_group() -> None:
    only = _draft("t1", "S1", 0.0, 0.6)
    groups = [SpeakerGroup(drafts=[only])]

    assert len(smooth_groups(groups, min_duration_ms=800)) == 1


def test_smooth_does_not_drop_track_without_reference() -> None:
    big = _draft("t1", "S1", 0.0, 10.0)
    short_other_track = _draft("t2", "S1", 0.0, 0.4)
    groups = [SpeakerGroup(drafts=[big]), SpeakerGroup(drafts=[short_other_track])]

    smoothed = smooth_groups(groups, min_duration_ms=800)

    # Spur t2 hat keinen Vergleichssprecher -> nichts wird verworfen.
    assert len(smoothed) == 2


def test_combine_embeddings_averages_and_normalizes() -> None:
    merged = combine_embeddings(
        [np.array([1.0, 0.0], dtype=np.float32), np.array([1.0, 0.0], dtype=np.float32)]
    )
    assert merged is not None
    assert np.isclose(float(np.linalg.norm(merged)), 1.0)
    assert combine_embeddings([None, None]) is None


def test_group_duration_and_first_start() -> None:
    first = _draft("t1", "S1", 2.0, 4.0)
    second = _draft("t1", "S2", 4.0, 6.0)
    group = SpeakerGroup(drafts=[first, second])

    assert group.duration_ms == 4000
    assert group.first_start == 2.0
