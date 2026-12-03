const categories = [
  { id: 'all', label: 'All products' },
  { id: 'bath', label: 'Bath' },
  { id: 'kitchen', label: 'Kitchen' },
  { id: 'shower', label: 'Showers' },
  { id: 'plumbing', label: 'Pipes & plumbing' },
  { id: 'electrical', label: 'Electrical' },
  { id: 'other', label: 'Other' },
];

const pageSize = 24;

const icons = {
  bath: '<path d="M5 11h14l-1.2 6.2a3 3 0 0 1-3 2.4H9.2a3 3 0 0 1-3-2.4L5 11Z"/><path d="M7 11V7a2 2 0 0 1 4 0v1M4 20l-1 1m17-1 1 1M9 14v2m6-2v2"/>',
  kitchen: '<path d="M4 12h16v6H4zM7 18v2m10-2v2M12 12V6m0 0a2.5 2.5 0 0 1 5 0v1h-5"/>',
  shower: '<path d="M6 7a6 6 0 0 1 12 0v2M18 9H8M10 9v2m4-2v2m4-2v2m-8 2v2m4-2v2m4-2v2M7 9v2"/>',
  plumbing: '<path d="M8 3v6a4 4 0 0 0 4 4h3a4 4 0 0 1 4 4v4M5 3h6M3 19h6m10-3v6"/>',
  electrical: '<path d="M18 3 6 13h7l-1 8 8-11h-7l5-7Z"/>',
  other: '<path d="M5 13.5 16 4l11 9.5M8 12v11h16V12M13 23v-7h6v7"/>',
};

const state = {
  products: [],
  store: null,
  category: 'all',
  brand: 'all',
  search: '',
  page: 1,
  quote: {},
};

const elements = {
  brandList: document.querySelector('#brand-list'),
  brandFilter: document.querySelector('#brand-filter'),
  categoryTabs: document.querySelector('#category-tabs'),
  productGrid: document.querySelector('#product-grid'),
  search: document.querySelector('#product-search'),
  resultCount: document.querySelector('#results-count'),
  emptyState: document.querySelector('#empty-state'),
  quoteCount: document.querySelector('#quote-count'),
  drawer: document.querySelector('#quote-drawer'),
  drawerCount: document.querySelector('#drawer-count'),
  drawerItems: document.querySelector('#drawer-items'),
  drawerEmpty: document.querySelector('#drawer-empty'),
  drawerFooter: document.querySelector('#drawer-footer'),
  backdrop: document.querySelector('#drawer-backdrop'),
  whatsappHint: document.querySelector('#whatsapp-hint'),
  toast: document.querySelector('#toast'),
};

const escapeHtml = (value) => String(value).replace(/[&<>"']/g, (character) => ({
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;',
})[character]);

const productCount = () => Object.values(state.quote).reduce((total, quantity) => total + quantity, 0);

function renderBrands() {
  elements.brandList.innerHTML = state.store.brands.map(({ name, url, logo }) => {
    const wordmark = logo
      ? `<img class="brand-logo-image" src="${escapeHtml(logo)}" alt="${escapeHtml(name)}" loading="lazy">`
      : `<span class="brand-wordmark">${escapeHtml(name)}</span>`;
    return url
      ? `<a href="${escapeHtml(url)}" target="_blank" rel="noreferrer" aria-label="${escapeHtml(name)} official website">${wordmark}</a>`
      : `<span class="brand-logo-label" title="Official website not linked">${wordmark}</span>`;
  }).join('');

  const brands = [...new Set(state.products.map((product) => product.brand))].sort();
  elements.brandFilter.insertAdjacentHTML('beforeend', brands
    .map((brand) => `<option value="${escapeHtml(brand)}">${escapeHtml(brand)}</option>`)
    .join(''));
  document.querySelector('#catalog-note').textContent = state.store.catalogNote;
}

function renderStoreContact() {
  const phoneNumbers = state.store.phoneNumbers || [];
  document.querySelector('#store-address').textContent = state.store.address;
  const mapLink = document.querySelector('#store-map-link');
  mapLink.href = state.store.googleMapsUrl;
  document.querySelector('#store-phones').innerHTML = phoneNumbers.map((phone) => {
    const digits = phone.replace(/\D/g, '');
    return `<a href="tel:+${digits}">${escapeHtml(phone)}</a>`;
  }).join('');
  const whatsappMessage = encodeURIComponent(`Hello ${state.store.name}, I would like to enquire about your products and wholesale pricing.`);
  document.querySelector('#store-whatsapp-links').innerHTML = (state.store.whatsappNumbers || []).map((phone) => {
    const digits = phone.replace(/\D/g, '');
    return `<a href="https://wa.me/${digits}?text=${whatsappMessage}" target="_blank" rel="noreferrer">WhatsApp ${escapeHtml(phone)} <span aria-hidden="true">↗</span></a>`;
  }).join('');
}

function renderCategoryTabs() {
  elements.categoryTabs.innerHTML = categories.map(({ id, label }) => (
    `<button class="category-tab${state.category === id ? ' is-active' : ''}" type="button" data-category="${id}" aria-pressed="${state.category === id}">${label}</button>`
  )).join('');
}

function visibleProducts() {
  const search = state.search.trim().toLocaleLowerCase();
  return state.products.filter((product) => {
    const matchesCategory = state.category === 'all' || product.category === state.category;
    const matchesBrand = state.brand === 'all' || product.brand === state.brand;
    const searchable = `${product.name} ${product.brand} ${product.productLine || ''} ${product.subcategory || ''} ${product.sku || ''} ${product.category} ${product.description}`.toLocaleLowerCase();
    return matchesCategory && matchesBrand && (!search || searchable.includes(search));
  });
}

function productArt(product) {
  return `<div class="product-art art-${escapeHtml(product.category)}" aria-hidden="true">
    <span class="art-index">${String(state.products.indexOf(product) + 1).padStart(2, '0')}</span>
    ${product.imageUrl && product.imageUrl.startsWith('img/') ? `<img class="product-photo" src="${escapeHtml(product.imageUrl)}" alt="" loading="lazy"><svg class="fallback-icon" viewBox="0 0 32 32" hidden>${icons[product.category] || icons.other}</svg>` : `<svg viewBox="0 0 32 32">${icons[product.category] || icons.other}</svg>`}
    <span class="art-label">${escapeHtml(product.category)}</span>
  </div>`;
}

function renderProducts() {
  const products = visibleProducts();
  const pageProducts = products.slice(0, state.page * pageSize);
  elements.resultCount.textContent = products.length > pageProducts.length
    ? `Showing ${pageProducts.length} of ${products.length} products`
    : `${products.length} ${products.length === 1 ? 'product' : 'products'}`;
  elements.emptyState.hidden = products.length > 0;
  document.querySelector('#load-more').hidden = pageProducts.length >= products.length;
  elements.productGrid.innerHTML = pageProducts.map((product) => {
    const quantity = state.quote[product.id] || 0;
    return `<article class="product-card">
      ${productArt(product)}
      <div class="product-info">
        <div class="product-kicker"><span title="${escapeHtml(product.productLine || product.brand)}">${escapeHtml(product.productLine ? `${product.brand} · ${product.productLine}` : product.brand)}</span><span>${escapeHtml(product.category)}</span></div>
        <h3>${escapeHtml(product.name)}</h3>
        <p>${escapeHtml(product.description)}</p>
        ${product.verificationStatus === 'requires-confirmation' ? '<span class="verification-note">Confirm model details</span>' : ''}
          ${product.sku ? `<span class="product-sku">SKU ${escapeHtml(product.sku)}</span>` : ''}
          ${product.availableSizes?.length ? `<span class="product-sku">Sizes: ${escapeHtml(product.availableSizes.slice(0, 3).join(', '))}${product.availableSizes.length > 3 ? '…' : ''}</span>` : ''}
          ${product.sourceUrl ? `<a class="source-link" href="${escapeHtml(product.storeListed ? product.storePageUrl : product.sourceUrl)}" target="_blank" rel="noreferrer">Product details <span aria-hidden="true">↗</span></a>` : ''}
          <div class="product-actions">
          <button class="add-button${quantity ? ' is-added' : ''}" type="button" data-add="${escapeHtml(product.id)}">
            ${quantity ? `<span class="added-check" aria-hidden="true">✓</span> Added (${quantity})` : '<span aria-hidden="true">＋</span> Add to quote'}
          </button>
          <button class="product-enquiry" type="button" data-enquire="${escapeHtml(product.id)}" aria-label="Ask for a quote for ${escapeHtml(product.name)}">↗</button>
        </div>
      </div>
    </article>`;
  }).join('');
}

function renderQuote() {
  const entries = Object.entries(state.quote)
    .filter(([, quantity]) => quantity > 0)
    .map(([id, quantity]) => ({ product: state.products.find((item) => item.id === id), quantity }))
    .filter((entry) => entry.product);
  const count = productCount();
  elements.quoteCount.textContent = count;
  elements.drawerCount.textContent = `(${count})`;
  elements.drawerEmpty.hidden = entries.length > 0;
  elements.drawerFooter.hidden = entries.length === 0;
  elements.drawerItems.innerHTML = entries.map(({ product, quantity }) => `
    <div class="quote-item">
      <div class="quote-item-art art-${escapeHtml(product.category)}">${product.imageUrl?.startsWith('img/')
        ? `<img class="quote-photo" src="${escapeHtml(product.imageUrl)}" alt="" loading="lazy"><svg class="fallback-icon" viewBox="0 0 32 32" aria-hidden="true" hidden>${icons[product.category] || icons.other}</svg>`
        : `<svg viewBox="0 0 32 32" aria-hidden="true">${icons[product.category] || icons.other}</svg>`}</div>
      <div class="quote-item-info"><span>${escapeHtml(product.productLine ? `${product.brand} · ${product.productLine}` : product.brand)}</span><h3>${escapeHtml(product.name)}</h3>
        ${product.sku ? `<span class="quote-item-sku">SKU ${escapeHtml(product.sku)}</span>` : ''}
        <button class="remove-item" type="button" data-remove="${escapeHtml(product.id)}">Remove</button>
      </div>
      <div class="quantity-control" aria-label="Quantity for ${escapeHtml(product.name)}">
        <button type="button" data-decrease="${escapeHtml(product.id)}" aria-label="Decrease quantity">−</button>
        <span>${quantity}</span>
        <button type="button" data-increase="${escapeHtml(product.id)}" aria-label="Increase quantity">＋</button>
      </div>
    </div>`).join('');
  elements.whatsappHint.textContent = validPhone()
    ? 'Your message will open in WhatsApp for you to review and send.'
    : 'Add the shop’s full WhatsApp number in data/store.json to enable enquiries.';
}

function validPhone() {
  return /^\d{8,15}$/.test(state.store.whatsappPhone);
}

function whatsappUrl(message) {
  if (!validPhone()) {
    showToast('Add a valid WhatsApp number to data/store.json before sending enquiries.');
    return null;
  }
  return `https://wa.me/${state.store.whatsappPhone}?text=${encodeURIComponent(message)}`;
}

function sendToWhatsApp(message) {
  const url = whatsappUrl(message);
  if (url) window.open(url, '_blank', 'noopener,noreferrer');
}

function itemMessage(product, quantity = 1) {
  const sku = product.sku ? `, SKU: ${product.sku}` : '';
  const productLine = product.productLine ? ` (${product.productLine})` : '';
  return `Hello ${state.store.name}, I would like a wholesale quote for:\n\n• ${product.name} — ${product.brand}${productLine}${sku} (Qty: ${quantity})\n\nPlease share your best price and availability.`;
}

function showToast(message) {
  elements.toast.textContent = message;
  elements.toast.classList.add('is-visible');
  window.clearTimeout(showToast.timeout);
  showToast.timeout = window.setTimeout(() => elements.toast.classList.remove('is-visible'), 3600);
}

function openDrawer() {
  elements.drawer.classList.add('is-open');
  elements.drawer.setAttribute('aria-hidden', 'false');
  elements.backdrop.hidden = false;
  document.body.classList.add('drawer-open');
  document.querySelector('#close-quote').focus();
}

function closeDrawer() {
  elements.drawer.classList.remove('is-open');
  elements.drawer.setAttribute('aria-hidden', 'true');
  elements.backdrop.hidden = true;
  document.body.classList.remove('drawer-open');
}

function addToQuote(id) {
  state.quote[id] = (state.quote[id] || 0) + 1;
  localStorage.setItem('saikumar-quote', JSON.stringify(state.quote));
  renderProducts();
  renderQuote();
  showToast('Added to your quote list.');
}

function updateQuantity(id, change) {
  state.quote[id] = (state.quote[id] || 0) + change;
  if (state.quote[id] <= 0) delete state.quote[id];
  localStorage.setItem('saikumar-quote', JSON.stringify(state.quote));
  renderProducts();
  renderQuote();
}

function loadSavedQuote() {
  const stored = JSON.parse(localStorage.getItem('saikumar-quote') || '{}');
  if (stored && typeof stored === 'object' && !Array.isArray(stored)) {
    state.quote = Object.fromEntries(Object.entries(stored)
      .filter(([id, quantity]) => state.products.some((product) => product.id === id)
        && Number.isInteger(quantity) && quantity > 0));
  }
}

function bindEvents() {
  elements.categoryTabs.addEventListener('click', (event) => {
    const button = event.target.closest('[data-category]');
    if (!button) return;
    state.category = button.dataset.category;
    state.page = 1;
    renderCategoryTabs();
    renderProducts();
  });
  elements.search.addEventListener('input', () => {
    state.search = elements.search.value;
    state.page = 1;
    renderProducts();
  });
  elements.brandFilter.addEventListener('change', () => {
    state.brand = elements.brandFilter.value;
    state.page = 1;
    renderProducts();
  });
  elements.productGrid.addEventListener('click', (event) => {
    const add = event.target.closest('[data-add]');
    const enquire = event.target.closest('[data-enquire]');
    if (add) addToQuote(add.dataset.add);
    if (enquire) {
      const product = state.products.find((item) => item.id === enquire.dataset.enquire);
      if (product) sendToWhatsApp(itemMessage(product));
    }
  });
  document.addEventListener('error', (event) => {
    if (!(event.target instanceof Element)) return;
    const image = event.target.closest('.product-photo, .quote-photo');
    if (!image) return;
    image.hidden = true;
    const fallback = image.nextElementSibling;
    if (fallback) fallback.hidden = false;
  }, true);
  elements.drawerItems.addEventListener('click', (event) => {
    const remove = event.target.closest('[data-remove]');
    const decrease = event.target.closest('[data-decrease]');
    const increase = event.target.closest('[data-increase]');
    if (remove) {
      delete state.quote[remove.dataset.remove];
      localStorage.setItem('saikumar-quote', JSON.stringify(state.quote));
      renderProducts();
      renderQuote();
    }
    if (decrease) updateQuantity(decrease.dataset.decrease, -1);
    if (increase) updateQuantity(increase.dataset.increase, 1);
  });
  document.querySelector('#open-quote').addEventListener('click', openDrawer);
  document.querySelector('#trade-quote').addEventListener('click', openDrawer);
  document.querySelector('#close-quote').addEventListener('click', closeDrawer);
  elements.backdrop.addEventListener('click', closeDrawer);
  document.querySelector('#browse-products').addEventListener('click', () => {
    closeDrawer();
    document.querySelector('#catalog').scrollIntoView({ behavior: 'smooth' });
  });
  document.querySelector('#send-quote').addEventListener('click', () => {
    const lines = Object.entries(state.quote)
      .map(([id, quantity]) => {
        const product = state.products.find((item) => item.id === id);
        const productLine = product?.productLine ? ` (${product.productLine})` : '';
        return product ? `• ${product.name} — ${product.brand}${productLine}${product.sku ? ` (SKU: ${product.sku})` : ''} (Qty: ${quantity})` : null;
      })
      .filter(Boolean);
    if (!lines.length) return;
    sendToWhatsApp(`Hello ${state.store.name}, I would like a wholesale quote for these products:\n\n${lines.join('\n')}\n\nPlease share your best prices and availability.`);
  });
  document.querySelector('#ask-anything').addEventListener('click', () => {
    sendToWhatsApp(`Hello ${state.store.name}, I am looking for a product not shown in your online catalogue. Could you please help me with availability and a quote?`);
  });
  document.querySelector('#reset-filters').addEventListener('click', () => {
    state.category = 'all';
    state.brand = 'all';
    state.search = '';
    state.page = 1;
    elements.search.value = '';
    elements.brandFilter.value = 'all';
    renderCategoryTabs();
    renderProducts();
  });
  document.querySelector('#load-more').addEventListener('click', () => {
    state.page += 1;
    renderProducts();
  });
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && elements.drawer.classList.contains('is-open')) closeDrawer();
  });
}

async function initialize() {
  const [storeResponse, productsResponse] = await Promise.all([
    fetch('data/store.json'),
    fetch('data/products.json'),
  ]);
  if (!storeResponse.ok || !productsResponse.ok) throw new Error('Unable to load the shop catalogue.');
  state.store = await storeResponse.json();
  state.products = await productsResponse.json();
  state.store.whatsappPhone = String(state.store.whatsappPhone || '').replace(/\D/g, '');
  state.store.phoneNumbers = (state.store.phoneNumbers || []).map((phone) => {
    const digits = String(phone).replace(/\D/g, '');
    return digits.length === 10 ? `+91${digits}` : `+${digits}`;
  });
  state.store.whatsappNumbers = (state.store.whatsappNumbers || [state.store.whatsappPhone]).map((phone) => {
    const digits = String(phone).replace(/\D/g, '');
    return digits.length === 10 ? `+91${digits}` : `+${digits}`;
  });
  loadSavedQuote();
  renderBrands();
  renderStoreContact();
  renderCategoryTabs();
  bindEvents();
  renderProducts();
  renderQuote();
  document.querySelector('#current-year').textContent = new Date().getFullYear();
}

initialize().catch((error) => {
  console.error(error);
  document.querySelector('#product-grid').innerHTML = '<p class="load-error">The catalogue could not be loaded. Please refresh the page.</p>';
});
