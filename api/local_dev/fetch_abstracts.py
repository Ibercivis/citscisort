"""
Build the committed snapshot of real abstracts the local environment seeds from.

    python local_dev/fetch_abstracts.py

Run by hand, rarely. The file it writes is committed, and `LOCAL-DEV.md` says
why and what the local environment does with it.

The source is OpenAlex (https://openalex.org), whose API needs no key.

**Allow-list, not deny-list.** `KEPT` below is the whole of what is read out of
each record and the script exits if OpenAlex returns anything else; `REFUSED`
names the fields about people that must never reach the snapshot, and is
asserted per record. Nothing is sent to OpenAlex but the query: no address, no
key, no identifier of whoever runs this.
"""
import json
import pathlib
import sys
import urllib.parse
import urllib.request

SNAPSHOT = pathlib.Path(__file__).with_name('abstracts.json')

# Read out of each record and nothing else.
KEPT = (
    'id',
    'doi',
    'title',
    'publication_year',
    'type',
    'cited_by_count',
    'abstract_inverted_index',
    'primary_location',
    'topics',
)

# Named here so a reader can see there is no field about a person in KEPT, and
# so the assertion below has something to check against.
REFUSED = (
    'authorships',
    'author',
    'corresponding_author_ids',
    'corresponding_institution_ids',
    'institutions',
    'affiliations',
)

WANTED = 60
API = 'https://api.openalex.org/works'


def reconstruct(inverted):
    """OpenAlex publishes abstracts as a word -> positions index."""
    if not inverted:
        return ''
    words = {}
    for word, positions in inverted.items():
        for position in positions:
            words[position] = word
    return ' '.join(words[position] for position in sorted(words))


def fetch(page):
    query = urllib.parse.urlencode({
        'filter': 'title_and_abstract.search:"citizen science",has_abstract:true,type:article',
        'select': ','.join(KEPT),
        'sort': 'cited_by_count:desc',
        'per-page': 50,
        'page': page,
    })
    request = urllib.request.Request(
        f'{API}?{query}',
        # A name for this script, and nothing about whoever is running it.
        headers={'User-Agent': 'citscisort-local-dev-seed'},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)['results']


def journal_of(record):
    location = record.get('primary_location') or {}
    source = location.get('source') or {}
    return (source.get('display_name') or '')[:500]


def areas_of(record):
    """The subject areas OpenAlex assigns. Not about anybody."""
    return sorted({
        (topic.get('field') or {}).get('display_name', '')
        for topic in (record.get('topics') or [])
    } - {''})


def main():
    records = []
    page = 1
    while len(records) < WANTED and page <= 4:
        for record in fetch(page):
            unexpected = set(record) - set(KEPT)
            if unexpected:
                sys.exit(f'OpenAlex returned fields the allow-list does not cover: {sorted(unexpected)}')
            for field in REFUSED:
                assert field not in record, f'{field} must never reach the snapshot'

            abstract_text = reconstruct(record.get('abstract_inverted_index'))
            title = (record.get('title') or '').strip()
            # A screen that shows an empty abstract teaches nothing, and the
            # classification task is reading the abstract.
            if len(abstract_text) < 300 or not title:
                continue

            records.append({
                'openalex_id': record['id'],
                'doi': (record.get('doi') or '').replace('https://doi.org/', ''),
                'title': title,
                'abstract_text': abstract_text,
                'publication_year': record.get('publication_year'),
                'times_cited': record.get('cited_by_count') or 0,
                'journal': journal_of(record),
                'research_areas': '; '.join(areas_of(record)),
            })
            if len(records) == WANTED:
                break
        page += 1

    if len(records) < WANTED:
        sys.exit(f'Only {len(records)} records passed the filters; wanted {WANTED}')

    SNAPSHOT.write_text(json.dumps({
        'source': 'OpenAlex (https://openalex.org), metadata CC0',
        'query': 'title_and_abstract.search:"citizen science", has_abstract, type:article',
        'fields_kept': list(KEPT),
        'note': (
            'Author names, affiliations and every other field about a person were '
            'dropped on download and are not in this file. The local environment '
            'invents an author line; the DOI is the way back to the real record.'
        ),
        'records': records,
    }, indent=1, ensure_ascii=False) + '\n')
    print(f'{SNAPSHOT.name}: {len(records)} abstracts')


if __name__ == '__main__':
    main()
