/* Szabad kapu a motornak. A rendszerre nem bízhatjuk: a Windows 1024 fölött bármit adhat, a Chromium viszont több tucat kaput tilt
   (például 4045, 6000, 10080), és azokon az ablak üres maradna. A tiltottak mind 10080-ig vannak, ezért a választás 20000 fölül megy. */
const net = require('net');

const free = port => new Promise(ok => {
  const s = net.createServer();
  s.once('error', () => ok(0));  // foglalt, vagy a Windows fenntartotta
  s.listen(port, '127.0.0.1', () => s.close(() => ok(port)));
});

module.exports = async (tries = 60, pick = () => 20000 + Math.floor(Math.random() * 40000)) => {
  for (let i = 0; i < tries; i++) { const port = await free(pick()); if (port) return port; }
  throw new Error('Nincs szabad kapu a gépen.');
};
