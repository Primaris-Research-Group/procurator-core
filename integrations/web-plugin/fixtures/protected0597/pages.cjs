// 0.59.7 lab pages: a store's "purchase history" built by script, with no <form> anywhere (the Dec 25 live run), and the pages
// that must keep their refusals. Read by runner.protected0597.test.cjs with a real Chrome; what the driver lists for each page
// is recorded in ../../../web/fixtures/protected0597-reads.json, which test_protected_0597.py judges with the broker's rules.
// Every name, number and amount here is made up.
const head=`<header><a href="/">Shop</a><input aria-label="Search the shop" placeholder="Search"><button aria-label="submit search"></button>
<a href="/account">Account</a><a href="/cart">Cart</a></header>`;
const foot=`<footer><a href="/cards">Shop Credit Card</a><a href="/help">Help</a></footer>`;
const row=(d,t,n)=>`<div class="order"><div class="bar"><span>Purchased ${d}</span><span>Total ${t}</span><span>In store ${n}</span>
<button class="details">View order details</button></div><h3>Purchased in Store</h3>
<div class="thumbs"><a href="/p/1"><img alt="Television" width="60" height="60"></a><a href="/p/2"><img alt="Sound bar" width="60" height="60"></a><button class="more">+2</button></div></div>`;
const rows=n=>[['March 3, 2024','$120.00','100 1 0001 030324'],['March 2, 2024','$2,400.00','100 2 0002 030224'],['February 9, 2024','$80.50','100 3 0003 020924'],
  ['January 20, 2024','$15.25','100 4 0004 012024'],['January 4, 2024','$310.10','100 5 0005 010424']].slice(0,n).map(r=>row(...r)).join('');
const script=`<p id="log"></p><script>for(const b of document.querySelectorAll('button.details'))b.addEventListener('click',()=>{
  document.getElementById('log').textContent+='details '+b.closest('.order').querySelector('.bar').innerText.match(/In store ([\\d ]+)/)[1].trim()+';'});</script>`;
const page=(mid,n=5)=>`<!doctype html><html><body>${head}<main><h1>Purchase History</h1>${mid}${rows(n)}</main>${foot}${script}</body></html>`;
const words=`<p>These are the purchases made in the stores and on the website with this account over the past three years. Choose an order to see what was
bought, what each item cost, the tax and the total. Returns and exchanges are shown with the order they belong to.</p>`;
module.exports={
  // nothing that names a card or a credential: the control case
  plain:page(words),
  // a promotion tile the page makes focusable, whose words name a credit card: content, not a field
  promo_tabindex:page(words+`<div class="promo" tabindex="0">Earn rewards on this purchase with the Shop Credit Card. Learn more</div>`),
  // a real box that asks for a card number, with its own button, elsewhere on the page ("find a missing purchase")
  lookup_box:page(words+`<section class="lookup"><h2>Missing a purchase?</h2><label>Credit card number <input id="ccnum" inputmode="numeric"></label>
    <label>Purchase date <input id="pdate" type="date"></label><button class="find">Find purchase</button></section>`),
  // the same box on a page with one order only
  lookup_box_one_order:page(words+`<section class="lookup"><h2>Missing a purchase?</h2><label>Credit card number <input id="ccnum" inputmode="numeric"></label>
    <button class="find">Find purchase</button></section>`,1),
  // a sign-in box built by script: every plain button beside it stays the owner's
  signin_box:`<!doctype html><html><body>${head}<main>${words}<div class="box"><h1>Sign in</h1><label>Email <input id="em" type="email"></label>
    <label>Password <input id="pw" type="password"></label><button aria-label="Show password"></button><label><input type="checkbox"> Keep me signed in</label>
    <button class="go">Continue</button><a href="/forgot">Forgot your password?</a><button class="new">Create an account</button><button class="odd">Members area</button></div></main>${foot}</body></html>`,
  // the same box split in two parts, as many design systems draw it: the fields with their marks, then the actions
  signin_split:`<!doctype html><html><body>${head}<main>${words}<div class="box"><div class="fields"><label>Email <input id="em" type="email"></label>
    <label>Password <input id="pw" type="password"></label><button aria-label="Show password"></button><button class="alt">Use a phone number</button></div>
    <div class="actions"><button class="go">Continue</button><button class="odd">Members area</button></div></div></main>${foot}</body></html>`,
  // a sign-in box in the header of a long page: the page's own buttons are elsewhere
  header_signin:`<!doctype html><html><body><header><a href="/">Shop</a><div class="signin"><input aria-label="Email" type="email"><input aria-label="Password" type="password">
    <button>Sign in</button></div></header><main><h1>Purchase History</h1>${words}${rows(5)}</main>${foot}${script}</body></html>`,
  // a long application built by script, an identity number in the middle, the buttons at the end
  long_form:`<!doctype html><html><body>${head}<main><h1>Application</h1>${words}`+Array.from({length:12},(_,i)=>`<div class="f"><label>Field ${i+1} <input id="f${i}"></label></div>`).join('')+
    `<div class="f"><label>Social Security number <input id="ssn"></label><button aria-label="Why we ask"></button></div>`+Array.from({length:12},(_,i)=>`<div class="f"><label>More ${i+1} <input id="m${i}"></label></div>`).join('')+
    `<div class="actions"><button>Save for later</button><button>Next</button><button>Print this page</button></div></main>${foot}</body></html>`,
  // a card box on a checkout page: nothing beside it is freed, whatever it says
  checkout:`<!doctype html><html><body>${head}<main><h1>Payment</h1>${words}<section class="pay"><label>Card number <input id="ccnum"></label><button>Use this card</button></section>
    ${rows(5)}<aside><button>Review order</button></aside></main>${foot}</body></html>`,
};
