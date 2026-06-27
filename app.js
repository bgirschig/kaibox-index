// Globals
const JSON_PATH = 'kaibox.json';
const THUMBS_FOLDER = 'covers/thumbs';
const FULL_COVERS_FOLDER = 'covers';

// Elements
const listContainer = document.getElementById('list');
const modalElement = document.getElementById('modal');
const modalImage = document.getElementById('modal-img');
const modalCloseButton = document.getElementById('modal-close');
const searchInput = document.getElementById('search');
const tagFiltersContainer = document.getElementById('tag-filters');

// In-memory catalog for filtering
let catalog = null;
let activeTag = null;
let currentQuery = '';

async function main() {
  catalog = await loadCatalog();
  renderCatalog(catalog);
  renderTagFilters(catalog);

  searchInput.addEventListener('input', evt => {
    currentQuery = evt.target.value;
    applyFilters();
  });
  initLightboxModal();
}

async function loadCatalog() {
  try {
    const response = await fetch(JSON_PATH);
    const catalog = await response.json();
    return catalog;
  } catch (err) {
    listContainer.textContent = 'Failed to load kaibox.json: ' + err.message;
    return {};
  }
}

function createItemElement(entry, numericKey) {
  const itemElement = document.createElement('div');
  itemElement.className = 'item';

  const coverWrap = document.createElement('div');
  coverWrap.className = 'cover-wrap';

  const coverImg = document.createElement('img');
  coverImg.className = 'cover';
  coverImg.alt = entry.title || '';
  if (entry.cover) {
    coverImg.src = `${THUMBS_FOLDER}/${entry.cover}`;
    coverImg.dataset.full = `${FULL_COVERS_FOLDER}/${entry.cover}`;
  } else {
    coverImg.src = 'assets/placeholder.svg';
    coverImg.dataset.full = '';
  }
  coverImg.addEventListener('error', () => { coverImg.src = 'assets/placeholder.svg'; });
  coverImg.addEventListener('click', () => openModal(coverImg.dataset.full, coverImg.alt));

  const idDiv = document.createElement('div');
  idDiv.className = 'index-label';
  const indexValue = entry.index ?? String(numericKey);
  idDiv.textContent = String(indexValue).replace(/^0+/, '') || '0';

  coverWrap.appendChild(coverImg);
  coverWrap.appendChild(idDiv);

  const metaDiv = document.createElement('div');
  metaDiv.className = 'meta';

  const titleDiv = document.createElement('div');
  titleDiv.className = 'title';
  titleDiv.textContent = entry.title || '';

  const artistDiv = document.createElement('div');
  artistDiv.className = 'artist';
  artistDiv.textContent = entry.artist || '';

  metaDiv.appendChild(titleDiv);
  metaDiv.appendChild(artistDiv);

  const tags = Array.isArray(entry.tags) ? entry.tags : [];
  if (tags.length > 0) {
    const tagsDiv = document.createElement('div');
    tagsDiv.className = 'tags';
    tags.forEach(tag => {
      const normalizedTag = normalizeTag(tag);
      const tagButton = document.createElement('button');
      tagButton.type = 'button';
      tagButton.className = 'tag-pill';
      tagButton.dataset.tag = normalizedTag;
      tagButton.textContent = formatTagLabel(tag);
      tagButton.addEventListener('click', (event) => {
        event.stopPropagation();
        toggleTagFilter(normalizedTag);
      });
      tagsDiv.appendChild(tagButton);
    });
    metaDiv.appendChild(tagsDiv);
  }

  itemElement.appendChild(coverWrap);
  itemElement.appendChild(metaDiv);
  return itemElement;
}

function renderCatalog(catalog) {
  const sortedKeys = Object.keys(catalog).map(k => parseInt(k, 10)).filter(n => !Number.isNaN(n)).sort((a, b) => a - b);

  for (const numericKey of sortedKeys) {
    const keyStr = String(numericKey);
    const entry = catalog[keyStr];
    if (!entry) continue;
    const el = createItemElement(entry, numericKey);
    el.dataset.key = keyStr;
    listContainer.appendChild(el);
  }
}

function renderTagFilters(catalog) {
  if (!tagFiltersContainer) return;
  tagFiltersContainer.innerHTML = '';

  const tagCounts = getTagCounts(catalog);
  if (tagCounts.length === 0) return;

  tagCounts.forEach(([tag]) => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'tag-filter-btn';
    button.textContent = formatTagLabel(tag);
    button.dataset.tag = tag;
    button.addEventListener('click', () => {
      toggleTagFilter(tag);
    });
    tagFiltersContainer.appendChild(button);
  });

  updateTagFilterState();
}

function getTagCounts(catalog) {
  const counts = new Map();
  const sortedKeys = Object.keys(catalog).map(k => parseInt(k, 10)).filter(n => !Number.isNaN(n)).sort((a, b) => a - b);

  for (const numericKey of sortedKeys) {
    const keyStr = String(numericKey);
    const entry = catalog[keyStr];
    if (!entry) continue;

    const tags = Array.isArray(entry.tags) ? entry.tags : [];
    tags.forEach(rawTag => {
      const tag = normalizeTag(rawTag);
      if (!tag) return;
      counts.set(tag, (counts.get(tag) || 0) + 1);
    });
  }

  return Array.from(counts.entries())
    .filter(([, count]) => count >= 3)
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .slice(0, 6);
}

function toggleTagFilter(tag) {
  activeTag = activeTag === tag ? null : tag;
  updateTagFilterState();
  applyFilters();
}

function updateTagFilterState() {
  if (tagFiltersContainer) {
    const buttons = tagFiltersContainer.querySelectorAll('.tag-filter-btn');
    buttons.forEach(button => {
      const isActive = button.dataset.tag === activeTag;
      button.classList.toggle('active', isActive);
    });
  }

  const tagPills = document.querySelectorAll('#list .tag-pill');
  tagPills.forEach(button => {
    const isActive = button.dataset.tag === activeTag;
    button.classList.toggle('active', isActive);
  });
}

function applyFilters() {
  const elements = document.querySelectorAll('#list .item');

  for (const el of elements) {
    const key = el.dataset.key;
    const entry = catalog[key];
    if (!entry) {
      el.style.display = 'none';
      continue;
    }

    const isVisible = itemMatchesQuery(entry, currentQuery) && itemMatchesTag(entry, activeTag);
    el.style.display = isVisible ? '' : 'none';
  }
}

function itemMatchesQuery(entry, query) {
  if (!query) return true;
  const title = (entry.title || '').toLowerCase();
  const artist = (entry.artist || '').toLowerCase();
  const idx = String(entry.index || '').toLowerCase();
  const tags = (Array.isArray(entry.tags) ? entry.tags : []).join(' ').toLowerCase();
  return title.includes(query) || artist.includes(query) || idx.includes(query) || tags.includes(query);
}

function itemMatchesTag(entry, tag) {
  if (!tag) return true;
  return (Array.isArray(entry.tags) ? entry.tags : []).some(itemTag => normalizeTag(itemTag) === tag);
}

function normalizeTag(tag) {
  return String(tag || '').trim().toLowerCase();
}

function formatTagLabel(tag) {
  return String(tag || '')
    .replace(/-/g, ' ')
    .replace(/\b\w/g, char => char.toUpperCase());
}

function openModal(fullImageSrc, altText) {
  if (!modalElement) return;
  modalImage.src = fullImageSrc;
  modalImage.alt = altText || '';
  modalElement.classList.add('open');
  modalElement.setAttribute('aria-hidden', 'false');
}

function closeModal() {
  if (!modalElement) return;
  modalElement.classList.remove('open');
  modalElement.setAttribute('aria-hidden', 'true');
  modalImage.src = '';
}

function initLightboxModal() {
  modalCloseButton.addEventListener('click', closeModal);
  modalElement.addEventListener('click', (event) => {
    if (event.target === modalElement) closeModal();
  });
  window.addEventListener('keydown', (event) => { if (event.key === 'Escape') closeModal(); });
}

// Start
main();
