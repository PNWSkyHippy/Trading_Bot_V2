/* Local file links only. No save payloads or passwords are stored here. */
(function (root, factory) {
    if (typeof module === 'object' && module.exports) module.exports = factory;
    else root.AstralFileHandles = factory(root.indexedDB);
})(typeof globalThis !== 'undefined' ? globalThis : this, function (indexedDB) {
    'use strict';
    let opening = null;
    function validHandle(handle) {
        return handle?.kind === 'file' && typeof handle.getFile === 'function' &&
            typeof handle.createWritable === 'function' && typeof handle.queryPermission === 'function';
    }
    function database() {
        if (!indexedDB) return Promise.resolve(null);
        if (!opening) opening = new Promise((resolve, reject) => {
            const request = indexedDB.open('astralDrift.fileLinks.v1', 1);
            let abandoned = false;
            request.onupgradeneeded = () => {
                if (!request.result.objectStoreNames.contains('links')) request.result.createObjectStore('links');
            };
            request.onsuccess = () => {
                if (abandoned) { request.result.close(); return; }
                const db = request.result;
                db.onversionchange = () => { db.close(); opening = null; };
                db.onclose = () => { opening = null; };
                resolve(db);
            };
            request.onerror = () => { abandoned = true; reject(new Error('Local file links could not be opened')); };
            request.onblocked = () => { abandoned = true; reject(new Error('Close older game tabs to reconnect local file links')); };
        }).catch(error => { opening = null; throw error; });
        return opening;
    }
    async function access(id, handle, writing) {
        if (typeof id !== 'string' || !id || id.length > 80) throw new Error('Invalid save file link');
        if (writing && !validHandle(handle)) throw new Error('Invalid local file handle');
        const db = await database();
        if (!db) return writing ? false : null;
        return new Promise((resolve, reject) => {
            const transaction = db.transaction('links', writing ? 'readwrite' : 'readonly');
            const store = transaction.objectStore('links');
            const request = writing ? store.put(handle, id) : store.get(id);
            let value = null;
            request.onsuccess = () => { value = request.result ?? null; };
            transaction.oncomplete = () => {
                if (!writing && value && !validHandle(value)) { reject(new Error('Saved file link is invalid; reconnect with Save As')); return; }
                resolve(writing ? true : value);
            };
            transaction.onerror = transaction.onabort = () => reject(new Error('Local file link could not be saved or restored'));
        });
    }
    return Object.freeze({ get: id => access(id, null, false), put: (id, handle) => access(id, handle, true) });
});
