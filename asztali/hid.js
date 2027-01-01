/* A weboldal ennyit kérhet az asztali programtól: mappa választása és a behúzott fájl útja. */
const {contextBridge, ipcRenderer, webUtils} = require('electron');
contextBridge.exposeInMainWorld('asztali', {
  valaszt: mappa => ipcRenderer.invoke('valaszt', !!mappa),
  ut: fajl => webUtils.getPathForFile(fajl),
  munkamappa: () => ipcRenderer.invoke('munkamappa'),
  munkamappaValaszt: () => ipcRenderer.invoke('munkamappa-valaszt'),
  munkamappaAt: vigye => ipcRenderer.invoke('munkamappa-at', !!vigye),
});
