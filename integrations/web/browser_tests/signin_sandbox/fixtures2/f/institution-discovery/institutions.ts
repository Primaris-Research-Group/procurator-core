const BASE_INSTITUTIONS = [
  'Alder Grove Clinic - agc',
  'Birchfield General - bfg',
  'Cedar Point Medical - cpm',
  'Dunmore Health - dmh',
  'Eastbrook Hospital - ebh',
  'Fernhill Infirmary - fhi',
  'Glenrock Medical Center - gmc',
  'Harbor View Hospital - hvh',
  'Ironwood Clinic - iwc',
  'Juniper Health System - jhs',
  'Kestrel Valley Hospital - kvh',
  'Lakeshore Medical - lsm',
  'Maplewood General - mwg',
  'Northgate Clinic - ngc',
  'Oakhaven Hospital - ohh',
  'Pinecrest Medical - pcm',
  'Quarry Hill Health - qhh',
  'Riverside Community Clinic - rcc',
  'Riverside Teaching Hospital - rth',
  'Stonebridge Hospital - sbh',
  'Thornfield Medical - tfm',
  'Upland Regional - upr',
  'Valemont Hospital - vmh',
  'Westbury Clinic - wbc',
  'Yarrow Health - yrh',
  'Zephyr Medical Center - zmc',
];

const PLACES = [
  'Alderbrook',
  'Ashford',
  'Barrow',
  'Beacon',
  'Bellweather',
  'Blackwood',
  'Bluewater',
  'Bramble',
  'Briarcliff',
  'Brookside',
  'Clearwater',
  'Cloverdale',
  'Coldspring',
  'Copperfield',
  'Crestview',
  'Crosswind',
  'Deepwater',
  'Driftwood',
  'Edgewater',
  'Elmhurst',
  'Fairhaven',
  'Foxglove',
  'Goldcrest',
  'Greenbrier',
  'greyhound',
  'Hawthorne',
  'Highland',
  'Holloway',
  'Kingsford',
  'Larkspur',
];

const KINDS = [
  { label: 'Academy of Sciences', tag: 'aos' },
  { label: 'Agricultural College', tag: 'agc' },
  { label: 'Biomedical Institute', tag: 'bmi' },
  { label: 'Campus Consortium', tag: 'ccs' },
  { label: 'City College', tag: 'ctc' },
  { label: 'Clinical Center', tag: 'clc' },
  { label: 'Community College', tag: 'cmc' },
  { label: 'Conservatory', tag: 'csv' },
  { label: 'Graduate School', tag: 'grs' },
  { label: 'Health Sciences', tag: 'hsc' },
  { label: 'Institute of Technology', tag: 'iot' },
  { label: 'Marine Laboratory', tag: 'mrl' },
  { label: 'Medical School', tag: 'mds' },
  { label: 'Polytechnic', tag: 'ply' },
  { label: 'Research University', tag: 'rsu' },
];

function buildFourHundredInstitutions(): string[] {
  const seen = new Set<string>(BASE_INSTITUTIONS);
  for (let p = 0; p < PLACES.length && seen.size < 400; p++) {
    const rawPlace = PLACES[p];
    const place = rawPlace.charAt(0).toUpperCase() + rawPlace.slice(1);
    const pCode = place.slice(0, 2).toLowerCase();
    for (let k = 0; k < KINDS.length && seen.size < 400; k++) {
      const kind = KINDS[k];
      const entry = `${place} ${kind.label} - ${pCode}${kind.tag}`;
      seen.add(entry);
    }
  }
  return Array.from(seen).slice(0, 400).sort((a, b) => a.localeCompare(b));
}

export const INSTITUTIONS: string[] = buildFourHundredInstitutions();
