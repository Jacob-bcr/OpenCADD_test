"""
chembl_bioactivities core — pure Python logic.

Adds .only() field selection, extra-field text parsing with unknown-field
dropping, and multi-relation filtering. Required fields for the cleanup
step are force-enabled regardless of UI state.
"""

from typing import Any, Callable, Iterable, List, Optional, Sequence, Tuple

import pandas as pd

try:
    from .net_utils import retry_transient
except ImportError:
    from net_utils import retry_transient


DEFAULT_PAGE_SIZE = 500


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


def fetch_bioactivities(
    target_chembl_id: str,
    activity_type: str = "IC50",
    units: str = "nM",
    relations: Sequence[str] = ("=",),
    assay_type: str = "B",
    fields: Sequence[str] = BIOACTIVITY_FIELDS_DEFAULT,
    page_size: int = DEFAULT_PAGE_SIZE,
    on_page: Optional[Callable[[int, int, Optional[int]], None]] = None,
    on_retry: Optional[Callable[[int, BaseException, float], None]] = None,
) -> pd.DataFrame:
    """Chunked ChEMBL bioactivity fetch with per-chunk retry.

    Two complementary speed-ups vs. the pre-0.0.7 version:

    1. **Match the client's internal page size to our chunk size** via
       `qs.set_page_size(page_size)`. Without this, each of our slices
       was being served from the client's default page size (~20) and
       taking many internal HTTP calls per slice; with it, one slice is
       one HTTP call.
    2. **Keep slicing (not `for rec in qs:`) so each chunk retries
       independently.** Wrapping the whole stream in one retry (the
       0.0.7 experiment) meant a mid-run 504 wasted everything collected
       so far — unworkable for 177k-row queries where ChEMBL latency is
       already high.

    `page_size=500` is a deliberate middle ground: big enough to cut
    round-trips by ~25× compared to the client default, small enough that
    ChEMBL's per-call latency on deep-offset slices stays below gateway
    timeouts most of the time. Bumping to 1000 (ChEMBL's cap) causes
    first-call 504s on large targets like EGFR.
    """
    def _init() -> Any:
        from chembl_webresource_client.new_client import new_client

        api = new_client.activity
        kwargs = _activity_filter_kwargs(
            target_chembl_id, activity_type, assay_type, relations
        )
        qs = api.filter(**kwargs).only(*fields)
        if hasattr(qs, "set_page_size"):
            try:
                qs.set_page_size(page_size)
            except Exception:
                pass
        return qs

    qs = retry_transient(_init, on_retry=on_retry)

    # Best-effort total count so the node can report "page k / total".
    total: Optional[int]
    try:
        total = retry_transient(lambda: int(len(qs)), on_retry=on_retry)
    except Exception:
        total = None

    all_rows: List[dict] = []
    offset = 0
    while True:
        def _fetch_page(off: int = offset) -> List[dict]:
            return list(qs[off:off + page_size])

        page = retry_transient(_fetch_page, on_retry=on_retry)
        if not page:
            break
        all_rows.extend(page)
        if on_page is not None:
            try:
                on_page(len(all_rows), offset + len(page), total)
            except Exception:
                pass
        # Advance by what we actually received. A short page can happen mid-run
        # (e.g. upstream proxy truncation) and must NOT be treated as end-of-data.
        # Stop only on an empty page (above) or when we've covered `total`.
        offset += len(page)
        if total is not None and offset >= total:
            break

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
