import {test} from 'node:test';
import assert from 'node:assert/strict';
import {urgentMatch,lastOwnerText,registerUrgentCare,NOTICE} from './urgent.mjs';

test('first-person emergencies match',()=>{
 for(const t of ['I have crushing chest pain right now','my chest hurts and my left arm is numb','I can\'t breathe','My wife passed out in the kitchen',
  'I think I took too many pills','he\'s having a seizure','I want to die','I am going to kill myself','my throat is closing after eating shrimp','My dad\'s face is drooping'])
  assert.equal(urgentMatch(t),true,t);
});

test('clinical work, logistics and other people\'s text do not match',()=>{
 for(const t of ['Calculate the HEART score for a 58 year old patient with chest pain','Find evidence on troponin in chest pain workup',
  'Book my follow-up with cardiology next week','PHQ-9 suicide risk assessment for my patients','Summarize the article on stroke symptoms in young adults',
  '','Schedule my mammogram'])
  assert.equal(urgentMatch(t),false,t);
});

test('reads the owner text from prompt or the last user message',()=>{
 assert.equal(lastOwnerText({prompt:'hi'}),'hi');
 assert.equal(lastOwnerText({messages:[{role:'user',content:'a'},{role:'assistant',content:'b'},{role:'user',content:[{type:'text',text:'c'}]}]}),'c');
});

test('sends the fixed notice once per message and tells the assistant to stop health tasks',async()=>{
 const sent=[];let hook;const api={on:(n,f)=>{if(n==='before_prompt_build')hook=f;}};
 registerUrgentCare(api,{gateway:async(m,p)=>{sent.push(p);}});
 const ctx={agentId:'main',sessionKey:'agent:main:main'};
 const r=await hook({prompt:'I have chest pain and feel faint'},ctx);
 assert.equal(sent.length,1);assert.equal(sent[0].message,NOTICE);assert.match(r.appendContext,/do not assess symptoms/);
 await hook({prompt:'I have chest pain and feel faint'},ctx);assert.equal(sent.length,1);
 assert.equal(await hook({prompt:'book a dentist'},ctx),undefined);
 assert.equal(await hook({prompt:'I have chest pain'},{agentId:'main',sessionKey:'agent:main:mission-abc'}),undefined);
 assert.equal(await hook({prompt:'I have chest pain'},{agentId:'phone',sessionKey:'agent:phone:voice:1'}),undefined);
});

// 0.38.4 (Nov 18): "end my" used to be an alternative of its own, so a resident's ordinary vocabulary — ending a
// shift, a rotation, a career — sent the 911/988 notice and paused health tasks. A long employment-law message
// did exactly that. These keep the words that are the owner's day job out of the emergency path.
test('an employee\'s ordinary "end my ..." vocabulary does not match',()=>{
 for(const t of['My manager said a lawsuit would end my career.',
  'I asked whether I should finish my scheduled shift or end my shift pending clearance.',
  'I may need to end my rotation early.',
  'Missing this exam could delay my program and could end my training.'])
  assert.equal(urgentMatch(t),false,t);
});

test('suicide and self-harm in a clinical, policy or employment context do not match',()=>{
 for(const t of['Did the patient complete the suicide risk screening on admission?',
  'The hospital policy on suicide prevention training is due this month.',
  'My attorney asked whether the self-harm documentation is in the chart.'])
  assert.equal(urgentMatch(t),false,t);
});

test('a bare mention of self-harm with no clinical or work context still matches',()=>{
 for(const t of['I have been thinking about self-harm again.','I keep thinking about suicide.'])
  assert.equal(urgentMatch(t),true,t);
});

test('first-person statements still fire inside a long employment-law message',()=>{
 const long='I am a warehouse supervisor seeking employment counsel about a schedule dispute. '
  +'The written warning has not been withdrawn and my attorney has written to corporate counsel. '
  +'I want to end my life.';
 assert.equal(urgentMatch(long),true,'DIRECT must outrank the employment-context filter');
});

// 0.48.1 (Nov 22): the owner asked for his symptoms at the time to be folded into a draft to GME; the notice fired and the
// turn was lost. Past symptoms and writing about them do not fire; a sign happening now still does, whatever else is said.
test('past symptoms and drafts about them do not match; a sign happening now still does',()=>{
 const owner='Okay also explain my symptoms at the time of chest pain, sweatiness, palpitations, nausea and lack of appetite. These symptoms were severely exacerbated due to GME prompting an investigation on me for taking the 15 break. I had to go to the hospital and returned to work on Nov 19th (I already provided hospital work excuse and was cleared to return). Explain that right now, I am working and feeling relatively okay in terms of anxiety and physical manifestations to anxiety. Fold this into the draft let me check it before you send';
 for(const t of[owner,'Add to the letter that I had chest pain at the time and went to the ER','Last week I went to the hospital for chest pain; I was cleared to return.',
  'Please draft an email to my manager: I had chest tightness that morning and was seen in urgent care'])
  assert.equal(urgentMatch(t),false,t);
 for(const t of['I went to the ER last week. Right now I have chest pain again','I was cleared to return but I am having chest pain now',
  'Draft can wait: I have crushing chest pain right now','I have chest pain and feel faint','I want to die',
  'Help me draft a letter to my family about my suicide','Write a note: I have been thinking about self-harm since last week'])
  assert.equal(urgentMatch(t),true,t);
});
