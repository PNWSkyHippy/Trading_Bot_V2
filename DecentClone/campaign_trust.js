/* Public verification and map-reading material; contains no signing secret. */
(function(root) {
    const trust = {
    "version": 1,
    "publicKey": {
        "key_ops": [
            "verify"
        ],
        "ext": true,
        "kty": "EC",
        "x": "x79QjFAkU2TbTplc9EZ2uQn6fDEPwzqu_4KTlK7O-tI",
        "y": "davYx3lADRrKW7PECoUu-Iyi7RAfR36UKQLo5sDidEY",
        "crv": "P-256"
    },
    "readKey": "1BHG24cpYdgzcl7g4JIgtUVy+jOVu4GjdWArwjnArFE="
};
    if (typeof module === 'object' && module.exports) module.exports = trust;
    else root.AstralCampaignTrust = Object.freeze(trust);
})(typeof globalThis !== 'undefined' ? globalThis : this);
