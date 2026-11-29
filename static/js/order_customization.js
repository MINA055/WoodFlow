/* Order measurements: toggle standard/custom mode and adjust dimensions by exactly 1 cm. */
(function () {
  'use strict';

  function initializeDimensionForms() {
    document.querySelectorAll('[data-dimension-form]').forEach((form) => {
      const mode = form.querySelector('[name="dimension_mode"]');
      const standardPanel = form.querySelector('[data-size-preset-panel]');
      const customPanel = form.querySelector('[data-size-custom-panel]');
      const standardSelect = form.querySelector('[name="standard_size"]');
      const lengthInput = form.querySelector('[name="length_cm"]');
      const widthInput = form.querySelector('[name="width_cm"]');
      const preview = form.querySelector('[data-size-preview]');
      if (!mode || !standardPanel || !customPanel) return;

      function updatePreview() {
        if (!preview || !lengthInput || !widthInput) return;
        const length = lengthInput.value || '—';
        const width = widthInput.value || '—';
        preview.textContent = `${length} × ${width} cm`;
      }

      function updatePanels() {
        const isCustom = mode.value === 'custom';
        const isStandard = mode.value === 'standard';
        standardPanel.hidden = !isStandard;
        customPanel.hidden = !isCustom;
        if (standardSelect) standardSelect.setAttribute('aria-required', isStandard ? 'true' : 'false');
        if (lengthInput) lengthInput.setAttribute('aria-required', isCustom ? 'true' : 'false');
        if (widthInput) widthInput.setAttribute('aria-required', isCustom ? 'true' : 'false');
        updatePreview();
      }

      form.querySelectorAll('[data-step][data-target]').forEach((button) => {
        button.addEventListener('click', () => {
          const input = document.getElementById(button.dataset.target);
          if (!input) return;
          const step = Number(button.dataset.step) || 0;
          const current = input.value === '' ? (step > 0 ? 0 : 2) : Number(input.value);
          const next = Math.max(1, Math.min(1000, current + step));
          input.value = String(next);
          input.dispatchEvent(new Event('input', { bubbles: true }));
          input.dispatchEvent(new Event('change', { bubbles: true }));
        });
      });
      [lengthInput, widthInput].filter(Boolean).forEach((input) => {
        input.addEventListener('input', updatePreview);
        input.addEventListener('change', updatePreview);
      });
      mode.addEventListener('change', updatePanels);
      updatePanels();
    });
  }

  function initializeSavedAddresses() {
    const dataElement = document.getElementById('saved-addresses-data');
    if (!dataElement) return;
    let addresses = [];
    try { addresses = JSON.parse(dataElement.textContent || '[]'); } catch (_error) { return; }

    document.querySelectorAll('[data-saved-address-select]').forEach((select) => {
      const form = select.closest('form');
      if (!form) return;
      const checkbox = form.querySelector('[name="save_address_book"]');
      const labelPanel = form.querySelector('[data-address-label-panel]');
      const fields = {
        customer_name: 'recipient_name', phone: 'phone', alternative_phone: 'alternative_phone',
        email: 'email', address: 'street_address', building_number: 'building_number',
        floor_number: 'floor_number', apartment_number: 'apartment_number',
        delivery_area: 'area', delivery_city: 'city', delivery_instructions: 'delivery_instructions'
      };
      let fillingSavedAddress = false;

      function updateSaveAddressPanel() {
        if (labelPanel) labelPanel.hidden = !(checkbox && checkbox.checked && !select.value);
      }

      function clearShortcutAfterManualEdit() {
        if (fillingSavedAddress || !select.value) return;
        select.value = '';
        select.dispatchEvent(new Event('change', { bubbles: true }));
        updateSaveAddressPanel();
      }

      select.addEventListener('change', async () => {
        const selectedAddress = addresses.find((item) => String(item.id) === String(select.value));
        if (!selectedAddress) { updateSaveAddressPanel(); return; }
        fillingSavedAddress = true;
        Object.entries(fields).forEach(([fieldName, addressKey]) => {
          const input = form.querySelector(`[name="${fieldName}"]`);
          if (input) input.value = selectedAddress[addressKey] || '';
        });
        const governorateSelect = form.querySelector('[data-governorate-select]');
        const districtSelect = form.querySelector('[data-district-select]');
        if (governorateSelect) {
          governorateSelect.value = selectedAddress.governorate || '';
          governorateSelect.dispatchEvent(new Event('change', { bubbles: true }));
          if (districtSelect && window.WoodFlowLocations) {
            await window.WoodFlowLocations.loadDistricts(governorateSelect, districtSelect, selectedAddress.district || '');
          }
        }
        if (checkbox) checkbox.checked = false;
        const note = form.querySelector('[data-address-load-note]');
        if (note) note.textContent = `Loaded saved address ${selectedAddress.id}. Change a delivery field to use a one-time address instead.`;
        fillingSavedAddress = false;
        updateSaveAddressPanel();
      });

      [...Object.keys(fields), 'governorate', 'district'].forEach((fieldName) => {
        const input = form.querySelector(`[name="${fieldName}"]`);
        if (input) {
          input.addEventListener('input', clearShortcutAfterManualEdit);
          input.addEventListener('change', clearShortcutAfterManualEdit);
        }
      });
      if (checkbox) checkbox.addEventListener('change', updateSaveAddressPanel);
      updateSaveAddressPanel();
    });
  }

  function initializeAccountMenus() {
    document.querySelectorAll('.nav-account-menu').forEach((menu) => {
      document.addEventListener('click', (event) => {
        if (menu.open && !menu.contains(event.target)) menu.open = false;
      });
      menu.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') { menu.open = false; const summary = menu.querySelector('summary'); if (summary) summary.focus(); }
      });
    });
  }

  function initializeOrderAddressSaveToggle() {
    document.querySelectorAll('[data-dimension-form] [name="save_address_book"]').forEach((checkbox) => {
      const form = checkbox.closest('form');
      const panel = form && form.querySelector('[data-address-label-panel]');
      const select = form && form.querySelector('[name="saved_address"]');
      if (!panel) return;
      const update = () => { panel.hidden = !(checkbox.checked && !(select && select.value)); };
      checkbox.addEventListener('change', update);
      if (select) select.addEventListener('change', update);
      update();
    });
  }

  function initialize() {
    initializeDimensionForms();
    initializeSavedAddresses();
    initializeAccountMenus();
    initializeOrderAddressSaveToggle();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initialize);
  } else {
    initialize();
  }
})();
