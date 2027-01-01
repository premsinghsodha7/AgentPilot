/* Ask the browser for a window and discard every non-window source. */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.AgentPilotWindowCapture = factory();
})(typeof globalThis === 'object' ? globalThis : this, function () {
  'use strict';
  async function capture(mediaDevices, readFrame, isCurrent) {
    if (!mediaDevices || typeof mediaDevices.getDisplayMedia !== 'function') throw new Error('Window capture is unavailable in this browser.');
    const stream = await mediaDevices.getDisplayMedia({video: {displaySurface: 'window'}, audio: false});
    try {
      const tracks = stream.getTracks(), videoTracks = stream.getVideoTracks();
      if (tracks.length !== 1 || videoTracks.length !== 1 || videoTracks[0].getSettings().displaySurface !== 'window') throw new Error('Choose one window. Full screens and tabs are not accepted.');
      if (!isCurrent()) throw new Error('Window capture was cancelled.');
      const image = await readFrame(stream);
      if (!isCurrent()) throw new Error('Window capture was cancelled.');
      return image;
    } finally {
      for (const track of stream.getTracks()) track.stop();
    }
  }
  return {capture};
});
