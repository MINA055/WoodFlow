(() => {
  'use strict';
  const language = () => document.documentElement.lang === 'ar' ? 'ar' : 'en';
  const chooseLabel = () => language() === 'ar' ? 'اختر المنطقة / الحي' : 'Choose an area / district';
  function buildAreaLabel(option) {
    const lang = language();
    const name = lang === 'ar' ? option.dataset.nameAr : option.dataset.nameEn;
    const parent = lang === 'ar' ? option.dataset.parentAr : option.dataset.parentEn;
    const coverage = lang === 'ar' ? option.dataset.coverageAr : option.dataset.coverageEn;
    return [name || option.dataset.nameEn, parent, coverage].filter(Boolean).join(' · ');
  }
  function refreshAreaLabels() {
    document.querySelectorAll('[data-district-select] option').forEach((option) => {
      if (option._woodFlowArea) option.textContent = buildAreaLabel(option);
    });
  }
  async function loadDistricts(governorate, district, preferred = '') {
    if (!governorate || !district) return;
    const selected = String(preferred || district.value || '');
    district.disabled = true;
    district.replaceChildren(new Option(chooseLabel(), ''));
    if (!governorate.value) return;
    try {
      const url = `${governorate.dataset.districtUrl || '/locations/districts/'}?governorate_id=${encodeURIComponent(governorate.value)}`;
      const response = await fetch(url, { credentials: 'same-origin', headers: { 'X-Requested-With': 'XMLHttpRequest' } });
      if (!response.ok) throw new Error('Unable to load areas');
      const payload = await response.json();
      (payload.results || []).forEach((item) => {
        const option = new Option('', String(item.id));
        option.dataset.nameAr = item.name_ar || '';
        option.dataset.nameEn = item.name_en || '';
        option.dataset.parentAr = item.parent_name_ar || '';
        option.dataset.parentEn = item.parent_name_en || '';
        option.dataset.deliverable = item.is_deliverable ? "yes" : "no";
        option.dataset.coverageAr = item.is_deliverable ? 'التوصيل متاح' : 'خارج نطاق التوصيل';
        option.dataset.coverageEn = item.is_deliverable ? 'Delivery available' : 'Outside delivery coverage';
        option._woodFlowArea = true;
        option.textContent = buildAreaLabel(option);
        district.add(option);
      });
      district.disabled = false;
      if (selected && Array.from(district.options).some((option) => option.value === selected)) district.value = selected;
      district.dispatchEvent(new Event('change', { bubbles: true }));
    } catch (_error) {
      district.replaceChildren(new Option(language() === 'ar' ? 'تعذر تحميل المناطق — حاول مرة أخرى' : 'Could not load areas — try again', ''));
      district.disabled = true;
    }
  }
  window.WoodFlowLocations = { loadDistricts, refreshAreaLabels };
  const languageObserver = new MutationObserver(() => refreshAreaLabels());
  languageObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] });
  function initialize() {
    document.querySelectorAll('[data-governorate-select]').forEach((governorate) => {
      const form = governorate.form || document;
      const district = form.querySelector('[data-district-select]');
      if (!district) return;
      const existing = district.value;
      governorate.addEventListener('change', () => loadDistricts(governorate, district, ''));
      if (governorate.value && district.options.length <= 1) loadDistricts(governorate, district, existing);
      district.disabled = !governorate.value;
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initialize);
  else initialize();
})();


// Show delivery coverage beside the area selector. Unsupported areas remain selectable
// for visibility but checkout validation explains why an order cannot be submitted.
document.addEventListener("change", function (event) {
  if (event.target && event.target.id === "id_district") {
    const note = document.getElementById("delivery-area-coverage-note");
    const selected = event.target.options[event.target.selectedIndex];
    if (!note || !selected) return;
    const allowed = selected.dataset.deliverable;
    if (allowed === "yes") { note.textContent = document.documentElement.lang === "ar" ? "بنوصّل للمنطقة دي. موعد التوصيل المتوقع خلال 10 أيام، والمصنع هيحدد اليوم بالضبط بعد التأكيد." : "We deliver to this area. Expected delivery is within 10 days; the factory confirms the exact date."; note.classList.remove("field-error"); }
    else if (allowed === "no") { note.textContent = document.documentElement.lang === "ar" ? "المنطقة دي خارج نطاق التوصيل حاليًا." : "This area is currently outside delivery coverage."; note.classList.add("field-error"); }
    else { note.textContent = note.dataset.defaultNote || ""; }
  }
});
