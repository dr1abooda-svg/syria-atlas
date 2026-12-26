import {measurement} from './analytics-config.js';

const dialog = document.getElementById('privacy-dialog');
const status = document.getElementById('analytics-state');
const consentKey = 'syria-atlas:measurement:v1';
const google = /^G-[A-Z0-9]+$/.test(measurement.google) ? measurement.google : '';
const cloudflare = /^[0-9a-f]{32}$/i.test(measurement.cloudflare) ? measurement.cloudflare : '';
let enabled = false;
let consent = readConsent();

function readConsent() {
  try { return localStorage.getItem(consentKey); }
  catch { return null; }
}

function updateConsent(value) {
  consent = value;
  try { localStorage.setItem(consentKey, value); }
  catch { /* The choice still applies to this page. */ }
}

function appendScript(src, data) {
  const script = document.createElement('script');
  script.src = src;
  script.async = true;
  if (data) script.dataset.cfBeacon = JSON.stringify(data);
  document.head.append(script);
}

function startMeasurement() {
  if (enabled || (!google && !cloudflare)) return;
  enabled = true;
  if (google) {
    window['ga-disable-' + google] = false;
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    window.gtag('js', new Date());
    window.gtag('config', google, {
      allow_google_signals: false,
      allow_ad_personalization_signals: false,
      page_location: location.origin + location.pathname
    });
    appendScript('https://www.googletagmanager.com/gtag/js?id=' + google);
  }
  if (cloudflare) {
    appendScript('https://static.cloudflareinsights.com/beacon.min.js', {token: cloudflare, spa: false});
  }
}

function showStatus() {
  status.textContent = !google && !cloudflare ? 'لم تُفعّل خدمة قياس الزيارات في هذه النسخة.'
    : consent === 'yes' ? 'القياس مسموح به في هذا المتصفح.'
      : 'القياس متوقف في هذا المتصفح.';
}

function stopMeasurement() {
  updateConsent('no');
  if (google) window['ga-disable-' + google] = true;
  if (enabled) location.reload();
  else dialog.close();
}

document.getElementById('privacy-open').addEventListener('click', () => {
  showStatus();
  dialog.showModal();
});
document.getElementById('privacy-close').addEventListener('click', () => dialog.close());
document.getElementById('privacy-deny').addEventListener('click', stopMeasurement);
document.getElementById('privacy-allow').addEventListener('click', () => {
  updateConsent('yes');
  startMeasurement();
  dialog.close();
});
window.addEventListener('storage', event => {
  if (event.key === consentKey && event.newValue !== 'yes' && enabled) stopMeasurement();
});
if (consent === 'yes') startMeasurement();
if (consent === null && (google || cloudflare)) {
  const footer = document.querySelector('.site-footer .wrap');
  const note = document.createElement('small');
  note.textContent = 'يمكنك اختيار السماح بقياس الزيارات من إعدادات الخصوصية.';
  footer.insertBefore(note, document.getElementById('privacy-open'));
}
