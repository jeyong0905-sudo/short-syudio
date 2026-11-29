/* GitHub Secrets용 libsodium sealed box (crypto_box_seal) — tweetnacl + blake2b로 구현.
   nonce = blake2b(임시공개키 || 받는공개키, 24바이트), 결과 = 임시공개키 || box(메시지) */
(function (global) {
  function concat(a, b) { const out = new Uint8Array(a.length + b.length); out.set(a); out.set(b, a.length); return out; }
  function sealedBox(message, publicKey) {
    const eph = global.nacl.box.keyPair();
    const nonce = global.blake2b(concat(eph.publicKey, publicKey), null, 24);
    return concat(eph.publicKey, global.nacl.box(message, nonce, publicKey, eph.secretKey));
  }
  function b64decode(s) { return Uint8Array.from(atob(s), (c) => c.charCodeAt(0)); }
  function b64encode(bytes) { let s = ""; bytes.forEach((b) => (s += String.fromCharCode(b))); return btoa(s); }
  /** GitHub 저장소 공개키(base64)로 비밀 값을 암호화해 base64로 돌려준다. */
  global.encryptSecret = function (value, publicKeyB64) {
    return b64encode(sealedBox(new TextEncoder().encode(value), b64decode(publicKeyB64)));
  };
})(typeof window !== "undefined" ? window : globalThis);
