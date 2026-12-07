"""Sprecher-Gruppierung: Cluster über Abschnitte/Spuren zu Personen zusammenfassen.

Die Diarization liefert pro Spur Cluster-Kürzel (``S1``, ``S2`` …). Diese sind
lokal und können dieselbe Person mehrfach enthalten (z. B. wenn eine Stimme in
mehreren Abschnitten oder in zwei Spuren auftaucht). Hier werden Cluster über
ihre **Stimm-Embeddings** zusammengeführt und sehr kurze Cluster geglättet, damit
die Zuordnung „das ist dieselbe Person“ stabiler wird.

Die Mikrofon-Spur (aufnehmende Person) wird bewusst **nicht** mit anderen Spuren
verschmolzen, damit Remote-Stimmen nicht versehentlich zum eigenen Label werden.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .speakers import AssignedSegment, cosine_similarity

OWNER_ROLE = "microphone"


@dataclass(slots=True)
class ClusterDraft:
    """Ein Diarization-Cluster einer Spur."""

    track_id: str
    role: str
    key: str
    assignments: list[AssignedSegment]
    embedding: np.ndarray | None = None

    @property
    def duration_ms(self) -> int:
        return sum(
            int(max(0.0, item.segment.end - item.segment.start) * 1000)
            for item in self.assignments
        )

    @property
    def first_start(self) -> float:
        return min((item.segment.start for item in self.assignments), default=float("inf"))

    @property
    def is_owner(self) -> bool:
        return self.role == OWNER_ROLE


@dataclass(slots=True)
class SpeakerGroup:
    """Eine Person (ggf. aus mehreren Clustern zusammengeführt)."""

    drafts: list[ClusterDraft] = field(default_factory=list)
    key: str = ""
    label: str = ""
    profile_id: str | None = None
    embedding: np.ndarray | None = None

    @property
    def assignments(self) -> list[AssignedSegment]:
        return [item for draft in self.drafts for item in draft.assignments]

    @property
    def duration_ms(self) -> int:
        return sum(draft.duration_ms for draft in self.drafts)

    @property
    def first_start(self) -> float:
        starts = [draft.first_start for draft in self.drafts if draft.assignments]
        return min(starts) if starts else float("inf")

    @property
    def is_owner(self) -> bool:
        return any(draft.is_owner for draft in self.drafts)

    @property
    def track_ids(self) -> set[str]:
        return {draft.track_id for draft in self.drafts}


def combine_embeddings(vectors: list[np.ndarray | None]) -> np.ndarray | None:
    """Mittelt Embeddings (L2-normalisiert); ``None``, wenn keins vorhanden ist."""
    usable = [
        np.asarray(vector, dtype=np.float32).ravel() for vector in vectors if vector is not None
    ]
    if not usable:
        return None
    if len(usable) == 1:
        vector = usable[0]
    else:
        sizes = {item.size for item in usable}
        if len(sizes) != 1:
            largest = max(sizes)
            usable = [item for item in usable if item.size == largest]
        vector = np.mean(np.stack(usable), axis=0).astype(np.float32)
    norm = float(np.linalg.norm(vector))
    return vector / norm if norm > 0 else None


def merge_drafts(
    drafts: list[ClusterDraft],
    *,
    threshold: float = 0.72,
) -> list[SpeakerGroup]:
    """Führt Cluster mit ähnlicher Stimme zusammen (Union-Find, gierig)."""
    usable = [draft for draft in drafts if draft.assignments]
    parent = list(range(len(usable)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        root_left, root_right = find(left), find(right)
        if root_left != root_right:
            parent[root_right] = root_left

    for left in range(len(usable)):
        for right in range(left + 1, len(usable)):
            first, second = usable[left], usable[right]
            # Mikrofon-Spur nie mit anderen Spuren mischen.
            if first.is_owner != second.is_owner:
                continue
            if first.embedding is None or second.embedding is None:
                continue
            if cosine_similarity(first.embedding, second.embedding) >= threshold:
                union(left, right)

    buckets: dict[int, SpeakerGroup] = {}
    for index, draft in enumerate(usable):
        group = buckets.setdefault(find(index), SpeakerGroup())
        group.drafts.append(draft)
    return list(buckets.values())


def smooth_groups(groups: list[SpeakerGroup], *, min_duration_ms: int = 800) -> list[SpeakerGroup]:
    """Glättet sehr kurze Cluster, indem sie dem zeitlich nächsten Sprecher zugeordnet werden.

    Ohne eine andere Person in derselben Spur bleibt die Gruppe unverändert –
    es wird nie Audio verworfen.
    """
    if not groups:
        return []
    survivors = [group for group in groups if group.duration_ms >= min_duration_ms]
    dropped = [group for group in groups if group.duration_ms < min_duration_ms]
    if not dropped or not survivors:
        return groups

    copied = [
        SpeakerGroup(
            drafts=[
                ClusterDraft(
                    track_id=draft.track_id,
                    role=draft.role,
                    key=draft.key,
                    assignments=list(draft.assignments),
                    embedding=draft.embedding,
                )
                for draft in group.drafts
            ],
            key=group.key,
        )
        for group in survivors
    ]

    for group in dropped:
        for draft in group.drafts:
            for assignment in draft.assignments:
                center = (assignment.segment.start + assignment.segment.end) / 2
                best: tuple[float, ClusterDraft] | None = None
                for candidate in copied:
                    for candidate_draft in candidate.drafts:
                        if candidate_draft.track_id != draft.track_id:
                            continue
                        for other in candidate_draft.assignments:
                            other_center = (other.segment.start + other.segment.end) / 2
                            distance = abs(other_center - center)
                            if best is None or distance < best[0]:
                                best = (distance, candidate_draft)
                if best is None:
                    # Keine Vergleichsperson in dieser Spur: Glättung abbrechen,
                    # damit keine Zuordnung verloren geht.
                    return groups
                best[1].assignments.append(assignment)

    return [group for group in copied if group.assignments]


__all__ = [
    "ClusterDraft",
    "OWNER_ROLE",
    "SpeakerGroup",
    "combine_embeddings",
    "merge_drafts",
    "smooth_groups",
]

