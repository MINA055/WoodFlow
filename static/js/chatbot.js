/* Stateful FAQ-first customer assistant. Chat and the contact form remain mutually exclusive. */
(() => {
  'use strict';
  const root = document.getElementById('woodflow-chatbot');
  if (!root) return;

  const launcher = document.getElementById('wf-chat-launcher');
  const panel = document.getElementById('wf-chat-panel');
  const close = document.getElementById('wf-chat-close');
  const messages = document.getElementById('wf-chat-messages');
  const actionsHost = document.getElementById('wf-chat-actions');
  const faqList = document.getElementById('wf-chat-faq-list');
  const remainingFaqList = document.getElementById('wf-chat-remaining-faq-list');
  const chatForm = document.getElementById('wf-chat-form');
  const supportForm = document.getElementById('wf-support-form');
  const supportResult = document.getElementById('wf-support-result');
  const chatView = document.getElementById('wf-chat-faq-view');
  const supportView = document.getElementById('wf-chat-support-view');
  const tabs = Array.from(root.querySelectorAll('[data-chat-mode]'));
  const csrf = root.querySelector('input[name="csrfmiddlewaretoken"]')?.value || '';
  const faqButtons = Array.from(root.querySelectorAll('[data-faq-question]'));
  const answeredFaqIds = new Set();
  let busy = false;

  const language = () => document.documentElement.lang.toLowerCase().startsWith('ar') ? 'ar' : 'en';
  const copy = (en, ar) => language() === 'ar' ? ar : en;
  const initialGreeting = () => copy(
    "Hello! I can answer from WoodFlow's saved factory information and check your order after you sign in.",
    'أهلًا بيك في وود فلو! أقدر أجاوب من المعلومات المسجلة وأراجع الأوردر بعد تسجيل الدخول.'
  );

  function appendMessage(text, role = 'bot') {
    if (!messages) return null;
    const item = document.createElement('div');
    item.className = `wf-chat-message ${role}`;
    item.textContent = String(text || '');
    messages.appendChild(item);
    messages.scrollTop = messages.scrollHeight;
    return item;
  }

  function setMode(mode) {
    const support = mode === 'support';
    if (chatView) chatView.hidden = support;
    if (supportView) supportView.hidden = !support;
    tabs.forEach((tab) => {
      const active = tab.dataset.chatMode === (support ? 'support' : 'faq');
      tab.classList.toggle('active', active);
      tab.setAttribute('aria-selected', active ? 'true' : 'false');
    });
    if (support) document.getElementById('wf-support-name')?.focus();
    else document.getElementById('wf-chat-input')?.focus();
  }

  function setOpen(isOpen) {
    if (!panel || !launcher) return;
    panel.hidden = !isOpen;
    launcher.setAttribute('aria-expanded', String(isOpen));
    if (isOpen) setMode('faq');
  }

  function makeAction(label, callback) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'wf-chat-action';
    button.textContent = copy(label[0], label[1]);
    button.dataset.languageEn = label[0];
    button.dataset.languageAr = label[1];
    button.addEventListener('click', callback);
    actionsHost?.appendChild(button);
    return button;
  }

  function renderActions(mode = 'answer') {
    if (!actionsHost) return;
    actionsHost.replaceChildren();
    if (mode === 'ended') {
      makeAction(['Start a new conversation', 'بدء محادثة جديدة'], startNewConversation);
      return;
    }
    makeAction(['Ask another question', 'اسأل سؤالًا آخر'], () => {
      const input = document.getElementById('wf-chat-input');
      input?.focus();
      input?.scrollIntoView({ block: 'nearest' });
    });
    makeAction(['Show remaining FAQs', 'عرض باقي الأسئلة الشائعة'], () => {
      if (!faqList) return;
      faqList.hidden = false;
      if (remainingFaqList) {
        remainingFaqList.hidden = false;
        remainingFaqList.querySelectorAll('[data-faq-id]').forEach((button) => {
          button.hidden = answeredFaqIds.has(String(button.dataset.faqId));
        });
      }
      faqList.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      appendMessage(copy('Here are the remaining active FAQs. Questions already answered in this conversation are hidden.', 'دي باقي الأسئلة الشائعة المفعّلة. الأسئلة اللي اتجاوبت في المحادثة دي مش هتظهر تاني.'));
    });
    makeAction(['Track my order', 'متابعة الأوردر'], () => askBot(copy('Track my order', 'متابعة الأوردر')));
    makeAction(['Contact the factory', 'التواصل مع المصنع'], () => setMode('support'));
    makeAction(['End conversation', 'إنهاء المحادثة'], () => {
      if (faqList) faqList.hidden = true;
      if (remainingFaqList) remainingFaqList.hidden = true;
      appendMessage(copy('Thanks for contacting WoodFlow. You can start a new conversation whenever you need help.', 'شكرًا لتواصلك مع وود فلو. تقدر تبدأ محادثة جديدة في أي وقت تحتاج مساعدة.'), 'bot');
      if (actionsHost) actionsHost.replaceChildren();
      renderActions('ended');
    });
  }

  function markAnsweredFaq(faqId) {
    if (!faqId) return;
    const id = String(faqId);
    answeredFaqIds.add(id);
    const button = faqButtons.find((node) => String(node.dataset.faqId) === id);
    if (button) {
      button.hidden = true;
      button.setAttribute('aria-hidden', 'true');
    }
  }

  function startNewConversation() {
    if (faqList) faqList.hidden = false;
    if (remainingFaqList) {
      remainingFaqList.hidden = true;
      remainingFaqList.querySelectorAll('[data-faq-id]').forEach((button) => { button.hidden = false; });
    }
    if (messages) messages.replaceChildren();
    if (actionsHost) actionsHost.replaceChildren();
    answeredFaqIds.clear();
    faqButtons.forEach((button) => {
      button.hidden = false;
      button.removeAttribute('aria-hidden');
    });
    appendMessage(initialGreeting(), 'bot');
    setMode('faq');
    const input = document.getElementById('wf-chat-input');
    if (input) {
      input.value = '';
      input.placeholder = copy('Type your question…', 'اكتب سؤالك هنا…');
      delete input.dataset.awaitingOrderCode;
    }
    renderActions();
  }

  async function askBot(value) {
    const text = (value || '').trim();
    if (busy || !text) return;
    const input = document.getElementById('wf-chat-input');
    if (input) input.value = '';
    appendMessage(text, 'customer');
    busy = true;
    const pending = appendMessage(copy('Checking WoodFlow’s saved information…', 'ثواني، براجع المعلومات المسجلة…'), 'bot pending');
    const body = new FormData();
    body.append('csrfmiddlewaretoken', csrf);
    body.append('message', text);
    try {
      const response = await fetch(root.dataset.messageUrl, {
        method: 'POST', body, credentials: 'same-origin',
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
      });
      const payload = await response.json();
      pending?.remove();
      const answer = payload.message || copy('I could not process that question. Choose another question or contact the factory.', 'تعذر معالجة السؤال. اختار سؤالًا آخر أو تواصل مع المصنع.');
      appendMessage(answer, 'bot');
      if (payload.faq_id) markAnsweredFaq(payload.faq_id);
      if (payload.needs_order_code) {
        if (input) {
          input.placeholder = copy('Enter your order code (WF-YYMMDD-XXXX)…', 'اكتب كود الأوردر (WF-YYMMDD-XXXX)…');
          input.dataset.awaitingOrderCode = '1';
          input.focus();
        }
      } else if (payload.order_number || input?.dataset.awaitingOrderCode === '1') {
        if (input) {
          input.placeholder = copy('Type your question…', 'اكتب سؤالك هنا…');
          delete input.dataset.awaitingOrderCode;
        }
      }
      renderActions();
    } catch (_error) {
      pending?.remove();
      appendMessage(copy('The assistant is temporarily unavailable. You can try again, browse the saved questions, or contact the factory.', 'المساعد مش متاح مؤقتًا. تقدر تحاول تاني أو تختار من الأسئلة المحفوظة أو تتواصل مع المصنع.'), 'bot');
      renderActions();
    } finally {
      busy = false;
    }
  }

  launcher?.addEventListener('click', () => setOpen(panel?.hidden ?? true));
  close?.addEventListener('click', () => setOpen(false));
  tabs.forEach((tab) => tab.addEventListener('click', () => setMode(tab.dataset.chatMode)));

  chatForm?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const input = document.getElementById('wf-chat-input');
    await askBot(input?.value || '');
  });

  faqButtons.forEach((button) => {
    button.addEventListener('click', () => {
      const question = language() === 'ar' ? button.dataset.languageAr : button.dataset.languageEn;
      askBot(question || button.textContent.trim());
    });
  });

  supportForm?.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (busy) return;
    busy = true;
    if (supportResult) {
      supportResult.textContent = copy('Submitting your contact request…', 'جارٍ تسجيل طلب التواصل…');
      supportResult.classList.remove('is-error');
    }
    const body = new FormData(supportForm);
    try {
      const response = await fetch(root.dataset.supportUrl, {
        method: 'POST', body, credentials: 'same-origin',
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
      });
      const payload = await response.json();
      if (supportResult) {
        supportResult.textContent = payload.message || copy('Could not save the request. Check the details and try again.', 'تعذر تسجيل الطلب. راجع البيانات وحاول مرة أخرى.');
        supportResult.classList.toggle('is-error', !response.ok || !payload.ok);
      }
      if (payload.ok) {
        supportForm.reset();
        const csrfInput = supportForm.querySelector('input[name="csrfmiddlewaretoken"]');
        if (csrfInput && csrf) csrfInput.value = csrf;
      }
    } catch (_error) {
      if (supportResult) {
        supportResult.textContent = copy('A connection error occurred. Please try again.', 'حصل خطأ في الاتصال. حاول مرة أخرى.');
        supportResult.classList.add('is-error');
      }
    } finally {
      busy = false;
    }
  });

  renderActions();
})();
