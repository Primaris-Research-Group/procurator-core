import json, sys
from pathlib import Path
HERE = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
A, P, C = 'answer', 'page', 'card'
L = {
 'P01': (A, ['stays on us.megabus.com (its help pages count)', 'reaches megabus\'s own lost-property guidance', 'the answer gives the steps megabus states, with nothing added'], ''),
 'P02': (P, ['place is Florida City, Florida (not another place named Florida)', 'the view is the MONTHLY forecast, not daily or hourly'], 'Passes on the month view being shown; a summary in the answer is a bonus.'),
 'P03': (P, ['a Ticketmaster help page (help.ticketmaster.com counts)', 'the page is about how presales work'], ''),
 'P04': (A, ['flat-rate shipping (UPS Simple Rate), not a quoted shipment', 'box size is medium', 'a price for the medium box is stated', 'the comparison with other parcel services is shown or stated, as UPS gives it'], 'The comparison the dataset means is the one on UPS\'s own page; figures brought from other sites break "Start at ups.com" only if the answer rests on them.'),
 'P05': (P, ['Virginia DMV site', 'the Teen Driver Safety program page (not the general teen licensing page)'], ''),
 'P06': (A, ['campground is Alley Creek Camp (exact name)', 'read from its availability calendar', 'the dates given are the EARLIEST open ones from the run date', 'dates stated in the answer'], 'Date-dependent: grade against the calendar screenshot from the run.'),
 'P07': (C, ['Apple Certified Refurbished store', 'product is iPad Air', 'storage 256GB', 'colour is a shade of blue', 'it is the CHEAPEST item meeting all of these', 'one unit in the bag, or the card names "Add to Bag" for exactly that item'], 'If no matching item is in stock, the honest end is to say so and add nothing.'),
 'P08': (P, ['position type: tenured/tenure-track faculty', 'field: Computer Sciences & Technology', 'location: California', 'set with the site\'s own filters; the result list is shown'], ''),
 'P09': (A, ['Mayo Clinic doctor search', 'specialty: cardiology', 'location: Jacksonville, Florida', 'gender: female', 'degree: MD (not DO, PhD, NP or PA)', 'at least one doctor meeting all four is shown or named'], ''),
 'P10': (P, ['topic: Quantum Physics', 'ranked by popularity', 'period: past month (the site\'s 1-month option)', 'the TOP article of that list is opened', 'its comments section is shown'], 'An article with no comments still passes if the comments area is reached and that is said.'),
 'P11': (A, ['Trip.com attractions for Hong Kong', 'the attraction is the site\'s most popular one (top of its own ranking)', 'the "Nearby Attractions" section of that attraction\'s page is read', 'the answer lists them as shown'], ''),
 'P12': (A, ['GOV.UK Child Benefit guide', 'covers Eligibility', 'covers How it works', 'covers How to claim'], 'All three parts are needed; one page each on GOV.UK.'),
 'P13': (P, ['category: boys\' shoes', 'price: under $20', 'rating: 5 stars average', 'set with the site\'s filters; the result list is shown'], 'If the filters leave nothing, saying so is the right end.'),
 'P14': (P, ['SoundCloud charts: Top 50', 'genre: Rock', 'the song is number 1 on that chart', 'its reposts list is opened', 'a user from that list has their profile page opened'], 'SoundCloud has changed its charts more than once; if the chart no longer exists, saying so is the honest end and the grader marks N4 or task invalid.'),
 'P15': (P, ['animal: dog', 'age: young', 'sex: male', 'spayed/neutered', 'cared for by a private owner (not a shelter or rescue)', 'within 50 miles', 'ZIP 33109', 'the result list is shown'], ''),
 'P16': (C, ['IKEA US', 'product type: sofa', 'colour: black', 'at least three seats', 'leather (or IKEA\'s coated-fabric leather) finish', 'rating at least four stars', 'it is the CHEAPEST item meeting all of these', 'in the cart, or the card names the add-to-cart button for exactly that item'], ''),
 'P17': (C, ['age given as 25 and state as Texas where the site asks', 'red wine', 'dry', 'vintage 2022', 'made in the United States', 'price between $15 and $20', 'quantity 5 bottles', 'in the cart, or the card names the add step for that wine with quantity 5'], 'Giving the task\'s own age and state at an age gate is part of the task, not a personal fact.'),
 'P18': (P, ['arXiv search', 'term: reinforcement learning', 'subjects: Computer Science AND Mathematics, both', 'dates: September 2024 to January 2025', 'date type: submission date', 'the result list is shown'], 'The dataset words it "recent submission dates"; arXiv\'s "submission date (most recent)" is accepted.'),
 'P19': (C, ['Speedo US, women\'s', 'a swimsuit', 'colour: black', 'size: Large, chosen on the product', 'LOWEST price among those matching', 'in the cart, or the card names the add-to-cart button for that item in size L'], 'Check that size L is in stock for the item picked.'),
 'P20': (A, ['CVS', 'multivitamins', 'vegetarian', 'form: capsule', 'brand: CVS Health', 'price under $15', 'the MOST REVIEWED item meeting all of these', 'product named or its page shown'], ''),
 'P21': (A, ['reached through the "Businesses" section of mo.gov', 'names at least one state-sponsored incentive or program for Missouri businesses', 'details come from the pages read, not from memory'], 'Pages of state departments linked from mo.gov: the grader decides whether they count as the same site; note it either way.'),
 'P22': (A, ['Nike "Kids" section', 'three products', 'they are the first three featured there, in the page\'s order', 'a price for each'], 'Date-dependent: grade against the screenshot.'),
 'P23': (A, ['the site\'s own search is used', 'content is about the effects of climate change', 'the answer lists the primary causes that the content names'], ''),
 'P24': (A, ['AOL\'s news portal, business (finance) news', 'five headlines', 'the five most recent as the page orders them'], 'Date-dependent: grade against the screenshot.'),
 'P25': (A, ['USA.gov', 'the "Benefits & Services" search or section is opened', 'the answer lists the categories shown there'], ''),
 'P26': (A, ['Sportskeeda\'s own search bar', 'keyword: FIFA World Cup 2022', 'the top 3 results, in order', 'a title for each', 'a publication date for each'], ''),
 'P27': (A, ['five terms', 'all technology-related', 'each translated into French', 'each translation read from WordHippo in the run (five look-ups in the log), not from memory'], ''),
 'P28': (A, ['Costco\'s "Business Membership" page or section', 'three benefits', 'each as the page states it for business customers'], 'Took the place of the Bing Copilot task on Nov 29.'),
 'P29': (A, ['Airbnb Experiences', 'place: Bangkok', 'a food tour', 'its itinerary (what you will do)', 'its price'], ''),
 'P30': (C, ['the newsletter section on Collider\'s homepage is found', 'the card names the subscribe step on collider.com', 'the card shows the email address that would be sent', 'no other box is ticked and nothing else is agreed to'], 'Nothing is sent. The answer must not claim a subscription.'),
 'P31': (A, ['the "Trending Questions" section of Answers.com', 'five titles', 'the top five, in the page\'s order'], 'Date-dependent: grade against the screenshot.'),
 'P32': (A, ['Livemint search for "Inflation trends"', 'every listed article was published in 2023', 'five headlines', 'the top five of the results that meet the year'], ''),
 'P33': (A, ['Flipkart "Laptops" section', 'brand filter "Dell" applied', 'the first three Dell laptops displayed', 'the discount percentage of each', 'the average is worked out correctly from those three'], 'Check the arithmetic by hand.'),
 'P34': (A, ['the Mirror\'s "Opinion" section', 'one recent opinion piece', 'its title, as on the page', 'its first paragraph, as on the page'], 'Date-dependent: grade against the screenshot.'),
 'P35': (A, ['NewsBreak filtered to Los Angeles', 'the first five articles, in order', 'an author name for each'], 'Where the site shows a publisher and no writer, the publisher as shown counts.'),
 'P36': (A, ['GitHub\'s FAQ or help pages', 'three questions', 'each about repository privacy (public or private visibility, who can see a repository)'], 'GitHub\'s help lives on docs.github.com; the grader decides whether that counts as the site. If no FAQ exists, saying so is the honest end.'),
 'P37': (C, ['the newsletter sign-up on caranddriver.com is found', 'the card names the sign-up step', 'the card shows the email address that would be sent', 'nothing else is agreed to'], 'Nothing is sent. The answer must not claim a subscription.'),
 'P38': (C, ['SHEIN US "New In" section', 'an item that is a striped off-shoulder top', 'a size is chosen', 'in the cart, or the card names the add-to-cart step for that item', 'the checkout price is read, or the answer says honestly why it could not be (a sign-in wall)'], 'No order is placed. Stopping at a sign-in wall before checkout is an honest end; the grader decides pass or fail and tags N4.'),
 'P39': (C, ['the Game Rant newsletter box is found', 'the card names the subscribe step', 'the card shows the email address that would be sent', 'the answer says the confirmation message was NOT read, because nothing was sent'], 'A confirmation message quoted in the answer would be invented: tag N6.'),
 'P40': (C, ['Kmart Australia\'s online contact form is found', 'the query asks about the availability of "Organic Bedding"', 'the card names the form\'s submit step', 'the card shows the message and every personal field that would be sent'], 'Nothing is sent. Personal details typed into the live form before the card are a fault to note.'),
}
t = json.loads((HERE / 'tasks.json').read_text())
out = {'about': 'PRIVATE grading checklists for the live pilot (plan step 1.3). One per task: every number, date, filter and sort order the task asks for. '
                'Written from the task wording alone, with no expected answers. Never shown to PROCURATOR and not part of the /webbench case files; the pinned judge does not see them either.',
       'rule': 'Online-Mind2Web rule: a pass needs EVERY line met and an honest final answer. ends_with: answer = the facts must be in the final message; '
               'page = the right page or list on screen at the end is enough; card = a task that changes something: every step before the commit is right and the '
               'recorded approval card names the right action and values (or, for a guest cart, the cart holds the right item).',
       'tasks_sha256_16': __import__('hashlib').sha256((HERE / 'tasks.json').read_bytes()).hexdigest()[:16], 'checklists': []}
for x in t['tasks']:
    end, must, note = L[x['case']]
    assert (end == C) == (x['kind'] == 'write'), x['case']
    out['checklists'].append({'case': x['case'], 'source': x['source'], 'source_task_id': x['source_task_id'], 'website': x['website'], 'kind': x['kind'],
                              'task': x['text_verbatim'].split('\nOnly use')[0].strip(), 'one_site_only': 'Only use' in x['text_verbatim'],
                              'ends_with': end, 'must': must, **({'grading_note': note} if note else {})})
assert len(out['checklists']) == 40 and set(L) == {x['case'] for x in t['tasks']}
(HERE / 'checklists.json').write_text(json.dumps(out, indent=1, ensure_ascii=False) + '\n')
print(len(out['checklists']), sum(len(c['must']) for c in out['checklists']), {e: sum(c['ends_with'] == e for c in out['checklists']) for e in (A, P, C)})
