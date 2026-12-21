import quickjs, json, uuid, pathlib, base64
ROOT = pathlib.Path(__file__).resolve().parent.parent
code = (ROOT/'gas-backend'/'Code.gs').read_text(encoding='utf-8')
ctx = quickjs.Context()
ctx.add_callable('__uuid', lambda: str(uuid.uuid4()))
ctx.eval('var Utilities = { getUuid: function(){ return __uuid(); } };')
ctx.eval(code)
js = r'''
(function(){
  var C = CRYPTO;
  var pt = C.utf8Encode('When I grow up, I want to be a watermelon');
  var asPriv = C.bytesToBig(C.b64UrlDecode('yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw'));
  var asPub = C.getPublicKey(asPriv);
  var expPub = C.b64UrlDecode('BP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8');
  var uaPub = C.b64UrlDecode('BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4');
  var auth = C.b64UrlDecode('BTBZMqHH6r4Tts7J_aSIgg');
  var salt = C.b64UrlDecode('DGv6ra1nlYgDCS1FRnbzlw');
  var body = C.encryptPush(uaPub, auth, pt, {asPrivateD: asPriv, asPublic: asPub, salt: salt});
  var got = C.b64UrlEncode(body);
  var exp = 'DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN';
  var out = {pubMatch: C.b64UrlEncode(asPub)===C.b64UrlEncode(expPub), bodyMatch: got===exp, got: got};
  // ecdh both ways
  var uaPriv = C.bytesToBig(C.b64UrlDecode('q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94'));
  var s1 = C.ecdhShared(asPriv, uaPub);
  var s2 = C.ecdhShared(uaPriv, expPub);
  out.ecdhMatch = C.b64UrlEncode(s1)===C.b64UrlEncode(s2) && C.b64UrlEncode(s1)==='kyrL1jIIOHEzg3sM2ZWRHDRB62YACZhhSlknJ672kSs';
  var t0 = Date.now ? Date.now() : 0;
  // ECDSA self-verify + VAPID JWT structure
  var priv = C.randomScalar();
  var pub = C.getPublicKey(priv);
  var msg = C.utf8Encode('hello');
  var sig = C.ecdsaSign(priv, msg);
  out.verifyOwn = C.verifyEcdsa(pub, msg, sig);
  var jwt = C.makeVapidJwt('https://fcm.googleapis.com', 'mailto:test@example.com', priv, pub, 1766300000, 3600);
  var parts = jwt.split('.');
  var si = C.utf8Encode(parts[0]+'.'+parts[1]);
  out.jwtVerify = C.verifyEcdsa(pub, si, C.b64UrlDecode(parts[2]));
  out.jwt = jwt;
  out.vapidPub = C.b64UrlEncode(pub);
  out.sha = C.b64UrlEncode(C.sha256(C.utf8Encode('abc')))===C.sha === undefined ? C.b64UrlEncode(C.sha256(C.utf8Encode('abc'))) : '';
  return JSON.stringify(out);
})()
'''
res = json.loads(ctx.eval(js))
print(json.dumps({k:v for k,v in res.items() if k!='jwt'}, ensure_ascii=False, indent=1))
open('/tmp/jwtprobe.json','w').write(json.dumps({'jwt':res['jwt'],'vapidPub':res['vapidPub']}))
