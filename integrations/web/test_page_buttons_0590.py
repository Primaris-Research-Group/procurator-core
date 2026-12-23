"""0.59.0: the Machines and Phone pages' buttons work on a page with no sign-in to approve.

Dec 22, the first tester install: "Create a code" answered "post is not a function", and "Same code: add" would have too, so no
computer could be added to a new server; the Phone page's number buttons only said "Reload the page." dashboard_vault.JS handed its
functions to the other scripts on its last line, after `if(!box)return;`. Here the real scripts run in Node on a stand-in page.
"""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

import dashboard_phone
import dashboard_setup
import dashboard_vault

HARNESS = r"""
let seen=null;const calls=[];const clicks=[];const els={};
function el(id){return els[id]||(els[id]={id,hidden:true,textContent:'',value:'',dataset:{},className:'',disabled:false,focus(){},append(){},appendChild(){},setAttribute(){},addEventListener(t,f){(this['on_'+t]=this['on_'+t]||[]).push(f);},querySelector(){return null;},querySelectorAll(){return [];}});}
const PRESENT=new Set(__PRESENT__);
globalThis.document={cookie:'',body:{dataset:{csrf:'c'}},querySelector:s=>PRESENT.has(s)?el(s):(s.startsWith('meta')?{content:'c',getAttribute:()=>'c'}:null),querySelectorAll:()=>[],getElementById:i=>PRESENT.has('#'+i)?el('#'+i):null,createElement:()=>el('new'+Math.random()),addEventListener:(t,f)=>{if(t==='click')clicks.push(f);}};
globalThis.window=globalThis;globalThis.location={reload(){},href:'',pathname:'/',origin:'https://box.example.com'};
globalThis.fetch=async(p,o)=>{calls.push([p,(o&&o.method)||'GET']);return {ok:true,status:200,headers:{get:()=>'application/json'},json:async()=>({message:'Added.',line:'box.example.com ABCD-EFGH',publicKey:{challenge:'AAAA',allowCredentials:[]}}),text:async()=>'{}'};};
Object.defineProperty(globalThis,'navigator',{configurable:true,value:{credentials:{get:async()=>({rawId:new Uint8Array([1]).buffer,response:{clientDataJSON:new Uint8Array([1]).buffer,authenticatorData:new Uint8Array([1]).buffer,signature:new Uint8Array([1]).buffer}})}}});
globalThis.setTimeout=()=>0;
__SCRIPTS__
(async()=>{const V=globalThis.procuratorVault||{};
 const press=async d=>{const b={dataset:d,disabled:false,closest(sel){return Object.keys(d).some(k=>sel.includes('[data-'+k.replace(/[A-Z]/g,c=>'-'+c.toLowerCase())+']'))?this:null;}};for(const f of clicks)await f({target:b,preventDefault(){}});};
 __PRESS__
 console.log(JSON.stringify({exported:Object.keys(V).sort(),calls,line:seen,last:els['#join-line']?els['#join-line'].textContent:null}));})();
"""


@unittest.skipUnless(shutil.which('node'), 'Node is not installed')
class PageButtons(unittest.TestCase):
    def run_page(self, scripts, present, press=''):
        js = (HARNESS.replace('__PRESENT__', json.dumps(present)).replace('__SCRIPTS__', '\n'.join(scripts)).replace('__PRESS__', press))
        with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False) as f:
            f.write(js)
        try:
            r = subprocess.run(['node', f.name], capture_output=True, text=True, timeout=30)
        finally:
            os.unlink(f.name)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        return json.loads(r.stdout.strip().splitlines()[-1])

    def test_a_computer_can_be_added_on_a_page_with_no_sign_in_to_approve(self):
        out = self.run_page([dashboard_vault.JS, dashboard_setup.JS], ['#join-line'],
                            "await press({joinMint:'1'});seen=els['#join-line'].textContent;await press({joinApprove:'j1'});")
        self.assertEqual([c for c in out['calls'] if '/vault/' in c[0]], [])
        ends = [c[0].split('/api', 1)[-1] for c in out['calls'] if c[1] == 'POST']
        self.assertIn('/machines/join', ends)
        self.assertIn('/machines/joins/j1/begin', ends)
        self.assertIn('box.example.com ABCD-EFGH', out['line'])
        self.assertNotIn('not a function', out['last'])

    def test_the_phone_page_gets_the_same_functions(self):
        out = self.run_page([dashboard_vault.JS, dashboard_phone.JS], ['#phone-msg'])
        self.assertEqual(out['exported'], ['asResp', 'post', 'pubGet'])


if __name__ == '__main__':
    unittest.main()
