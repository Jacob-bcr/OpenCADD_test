"""
chembl_bioactivities core — pure Python logic.

Adds .only() field selection, extra-field text parsing with unknown-field
dropping, and multi-relation filtering. Required fields for the cleanup
step are force-enabled regardless of UI state.
"""

import csv
import os
from typing import Any, Callable, Iterable, List, Optional, Sequence, Tuple

import pandas as pd

try:
    from .net_utils import retry_transient
except ImportError:
    from net_utils import retry_transient


DEFAULT_PAGE_SIZE = 100


BIOACTIVITY_FIELDS_REQUIRED: Tuple[str, ...] = (
    "molecule_chembl_id",
    "standard_value",
    "standard_units",
    "relation",
)

BIOACTIVITY_FIELDS_DEFAULT: Tuple[str, ...] = (
    "activity_id",
    "assay_chembl_id",
    "assay_description",
    "assay_type",
    "molecule_chembl_id",
    "type",
    "standard_units",
    "relation",
    "standard_value",
    "target_chembl_id",
    "target_organism",
)

BIOACTIVITY_FIELDS_OPTIONAL: Tuple[str, ...] = (
    "pchembl_value",
    "data_validity_comment",
    "upper_value",
    "canonical_smiles",
)

BIOACTIVITY_FIELDS_KNOWN: Tuple[str, ...] = tuple(
    sorted(
        set(BIOACTIVITY_FIELDS_DEFAULT)
        | set(BIOACTIVITY_FIELDS_OPTIONAL)
        | {
            "activity_comment",
            "bao_endpoint",
            "bao_format",
            "bao_label",
            "document_chembl_id",
            "document_journal",
            "document_year",
            "ligand_efficiency",
            "molecule_pref_name",
            "parent_molecule_chembl_id",
            "potential_duplicate",
            "qudt_units",
            "record_id",
            "src_id",
            "standard_flag",
            "standard_relation",
            "standard_text_value",
            "standard_type",
            "standard_upper_value",
            "target_pref_name",
            "target_tax_id",
            "text_value",
            "toid",
            "units",
            "uo_units",
            "value",
        }
    )
)

RELATIONS_KNOWN: Tuple[str, ...] = ("=", "<", "<=", ">", ">=", "~")


def select_fields(
    checked: Iterable[str],
    extras_raw: str,
    known: Sequence[str] = BIOACTIVITY_FIELDS_KNOWN,
    required: Sequence[str] = BIOACTIVITY_FIELDS_REQUIRED,
) -> Tuple[List[str], List[str], List[str]]:
    """Merge checkbox + extras, drop unknowns, force required on.

    Returns (selected_fields, dropped_unknowns, forced_required).
    `forced_required` lists required fields that the caller had not ticked;
    the node logs them so the user sees why their un-ticks were ignored.
    """
    known_set = set(known)
    selected: List[str] = []
    seen: set = set()
    checked_set = {(c or "").strip() for c in checked if (c or "").strip()}

    forced: List[str] = []
    for name in required:
        if name not in checked_set:
            forced.append(name)
        if name in known_set and name not in seen:
            selected.append(name)
            seen.add(name)

    for name in checked_set:
        if name in known_set and name not in seen:
            selected.append(name)
            seen.add(name)

    dropped: List[str] = []
    for raw in (extras_raw or "").replace(";", ",").split(","):
        name = raw.strip()
        if not name:
            continue
        if name not in known_set:
            dropped.append(name)
            continue
        if name not in seen:
            selected.append(name)
            seen.add(name)

    return selected, dropped, forced


def select_relations(
    checked: Iterable[str], known: Sequence[str] = RELATIONS_KNOWN
) -> List[str]:
    """Deduplicate and validate the checked relations. Falls back to ['='].

    Unknown entries are silently dropped (the UI shouldn't produce any, but
    the pure function is defensive for anyone calling it programmatically).
    """
    known_set = set(known)
    out: List[str] = []
    for name in checked:
        name = (name or "").strip()
        if name and name in known_set and name not in out:
            out.append(name)
    if not out:
        out = ["="]
    return out


def _activity_filter_kwargs(target_chembl_id: str, activity_type: str, assay_type: str,
                            relations: Sequence[str]) -> dict:
    kwargs = dict(
        target_chembl_id=target_chembl_id,
        type=activity_type,
        assay_type=assay_type,
    )
    rels = list(relations) or ["="]
    if len(rels) == 1:
        kwargs["relation"] = rels[0]
    else:
        kwargs["relation__in"] = rels
    return kwargs


def _load_raw_cache(cache_path: str) -> List[dict]:
    if not cache_path or not os.path.exists(cache_path):
        return []
    try:
        with open(cache_path, "r", newline="", encoding="utf-8") as fh:
            return list(csv.DictReader(fh))
    except Exception:
        return []


def _append_raw_cache(cache_path: str, rows: List[dict], fieldnames: Sequence[str]) -> None:
    if not cache_path or not rows:
        return
    is_new = not os.path.exists(cache_path) or os.path.getsize(cache_path) == 0
    try:
        with open(cache_path, "a", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(fieldnames), extrasaction="ignore")
            if is_new:
                w.writeheader()
            for r in rows:
                w.writerow({k: r.get(k, "") for k in fieldnames})
    except Exception:
        pass


def fetch_bioactivities(
    target_chembl_id: str,
    activity_type: str = "IC50",
    units: str = "nM",
    relations: Sequence[str] = ("=",),
    assay_type: str = "B",
    fields: Sequence[str] = BIOACTIVITY_FIELDS_DEFAULT,
    page_size: int = DEFAULT_PAGE_SIZE,
    cache_path: Optional[str] = None,
    on_page: Optional[Callable[[int, int, Optional[int]], None]] = None,
    on_retry: Optional[Callable[[int, BaseException, float], None]] = None,
    on_resume: Optional[Callable[[int], None]] = None,
) -> pd.DataFrame:
    """Fresh-queryset-per-chunk ChEMBL bioactivity fetch, with on-disk resume.

    Why a fresh queryset per chunk:
    `chembl_webresource_client`'s `set_page_size(N)` only takes effect on
    the *first* slice of a given queryset — after that, the client reverts
    to its internal default (~20 rows per HTTP call) regardless of the
    slice width we ask for. Building a new queryset for every chunk and
    requesting `qs_fresh[offset:offset+page_size]` as its *first* slice
    lets us stay on the fast path for the whole fetch.

    Why the cache file:
    If a chunk fails after multiple retries (or the user cancels the run),
    everything we've collected so far is already on disk at `cache_path`.
    The next invocation loads that CSV and starts the fetch at
    `len(cached)` — so a crashed 50k-row fetch resumes where it left off
    instead of starting from zero.

    `page_size=100` is the practical sweet spot per experiments on EGFR:
    the "first slice" trick reliably delivers 100 rows per round-trip at
    that size without stressing EBI into 500s.
    """
    all_fields = tuple(fields)
    cached_rows: List[dict] = _load_raw_cache(cache_path) if cache_path else []
    if cached_rows and on_resume is not None:
        try:
            on_resume(len(cached_rows))
        except Exception:
            pass

    def _make_qs() -> Any:
        from chembl_webresource_client.new_client import new_client

        api = new_client.activity
        kwargs = _activity_filter_kwargs(
            target_chembl_id, activity_type, assay_type, relations
        )
        qs = api.filter(**kwargs).only(*all_fields)
        if hasattr(qs, "set_page_size"):
            try:
                qs.set_page_size(page_size)
            except Exception:
                pass
        return qs

    # Best-effort total count so the node can report "k / total".
    total: Optional[int]
    try:
        total = retry_transient(lambda: int(len(_make_qs())), on_retry=on_retry)
    except Exception:
        total = None

    new_rows: List[dict] = []
    offset = len(cached_rows)
    while True:
        if total is not None and offset >= total:
            break

        def _fetch_page(off: int = offset) -> List[dict]:
            # Fresh queryset per chunk so each slice is the "first slice"
            # on its own queryset and the client honours page_size.
            qs_i = _make_qs()
            return list(qs_i[off:off + page_size])

        page = retry_transient(_fetch_page, on_retry=on_retry)
        if not page:
            break

        _append_raw_cache(cache_path, page, all_fields) if cache_path else None
        new_rows.extend(page)
        total_collected = len(cached_rows) + len(new_rows)
        if on_page is not None:
            try:
                on_page(total_collected, offset + len(page), total)
            except Exception:
                pass
        offset += len(page)

    all_rows = cached_rows + new_rows
    df = pd.DataFrame.from_records(all_rows)
    return clean_bioactivities(df, units=units, relations=relations)


def load_frozen_bioactivities(
    path: str,
    target_chembl_id: str,
    units: str = "nM",
    relations: Sequence[str] = ("=",),
) -> pd.DataFrame:
    df = pd.read_csv(path)
    if "target_chembl_id" in df.columns and target_chembl_id:
        df = df[df["target_chembl_id"] == target_chembl_id]
    return clean_bioactivities(df, units=units, relations=relations)


def clean_bioactivities(
    df: pd.DataFrame,
    units: str = "nM",
    relations: Sequence[str] = ("=",),
) -> pd.DataFrame:
    """Drop rows with any missing value, keep requested units and relations,
    dedupe by molecule, rename standard_value->IC50 and standard_units->units.
    """
    if df.empty:
        return df.reset_index(drop=True)

    df = df.dropna(axis=0, how="any")
    if "standard_units" in df.columns:
        df = df[df["standard_units"] == units]
    if relations and "relation" in df.columns:
        rels = list(relations)
        df = df[df["relation"].isin(rels)]
    if "molecule_chembl_id" in df.columns:
        df = df.drop_duplicates("molecule_chembl_id", keep="first")

    rename_map = {}
    if "standard_value" in df.columns:
        rename_map["standard_value"] = "IC50"
    if "standard_units" in df.columns:
        rename_map["standard_units"] = "units"
    if rename_map:
        df = df.rename(columns=rename_map)

    if "IC50" in df.columns:
        df["IC50"] = pd.to_numeric(df["IC50"], errors="coerce")
        df = df.dropna(subset=["IC50"])
        df = df[df["IC50"] > 0]

    return df.reset_index(drop=True)
