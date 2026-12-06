// Runs before any target module. The bundle must not reach the network; CSP connect-src 'none' is the second wall.
// Calls fail the way a dropped connection does, so target code handles them as ordinary errors.
const refuse = (kind: string) => new TypeError(`${kind} is disabled in the Studio preview`)
window.fetch = () => Promise.reject(refuse("fetch"))
XMLHttpRequest.prototype.open = function () {}
XMLHttpRequest.prototype.send = function (this: XMLHttpRequest) {
  setTimeout(() => {
    this.dispatchEvent(new ProgressEvent("error"))
    this.dispatchEvent(new ProgressEvent("loadend"))
  })
}
const blocked = function () {
  throw refuse("socket")
} as unknown
Object.assign(window, { WebSocket: blocked, EventSource: blocked })
navigator.sendBeacon = () => false
