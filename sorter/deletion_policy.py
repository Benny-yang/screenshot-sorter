"""Decide which screenshots end up in the delete folder.

Order of precedence (the report page mirrors this in JavaScript):
1. the user's own choice for that screenshot;
2. kept, when its name was checked in a list (screenshots taken out of the lists don't count);
3. the automatic verdict.
"""

from sorter.categories import CATEGORY_BY_CODE, NAMED_CATEGORY_CODES, normalise_name
from sorter.result_store import SortedRecord
from sorter.selection_store import Selection


def hashes_kept_by_list(
    records: list[SortedRecord], selections: list[Selection], excluded_hashes: set[str]
) -> set[str]:
    kept_names = {(selection.category, selection.name_key) for selection in selections}
    return {
        record.content_hash
        for record in records
        if record.content_hash not in excluded_hashes
        and (record.category, _name_key(record)) in kept_names
    }


def should_delete(record: SortedRecord, choices: dict[str, bool], kept_hashes: set[str]) -> bool:
    if record.content_hash in choices:
        return choices[record.content_hash]
    if record.content_hash in kept_hashes:
        return False
    return record.is_deletable


def _name_key(record: SortedRecord) -> str:
    if record.category not in NAMED_CATEGORY_CODES:
        return ""
    name_field = CATEGORY_BY_CODE[record.category].fields[0].key
    return normalise_name(record.fields.get(name_field, ""))
