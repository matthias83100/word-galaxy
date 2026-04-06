import { GalaxyRenderer } from './renderer.js?v=3';
import { fetchMapData } from './modules/api.js?v=3';
import { initFilters, filterByComponent, clearComponentFilter, updateClusterDropdown } from './modules/filters.js?v=3';
import { showFlashcard } from './modules/flashcard.js?v=3';
import { loadSuggestions } from './modules/suggestions.js?v=3';
import { setupAddWordListeners } from './modules/addWord.js?v=3';
import { setupQuizListeners, handleRating, resetQuizModal } from './modules/quiz.js?v=3';

let renderer;
let allWords = [];
let isGuest = false;
let currentPreferredClusters = 7;

// Initialize Application
document.addEventListener('DOMContentLoaded', async () => {
    isGuest = JSON.parse(document.getElementById('is-guest').textContent);
    renderer = new GalaxyRenderer('container');

    if (isGuest) {
        setupGuestMode();
    }

    renderer.onWordClick = (wordInfo) => showFlashcard(wordInfo, allWords, refreshMap, isGuest);

    await refreshMap();

    // Initialize modules
    initFilters(renderer, () => allWords);
    setupAddWordListeners(refreshMap);
    setupQuizListeners(() => allWords);

    // Initial setups
    setupGlobalModals();
    setupReorientButton();
    setupProfileDropdown();
    setupSettingsModal();
    setupFilterSheet();
    setupBottomActionBar();

    // Expose necessary functions to window
    exposeGlobals();
});

async function refreshMap(newData = null) {
    try {
        if (newData && !newData.status) {
            if (Array.isArray(newData)) {
                allWords = newData;
            } else {
                allWords = newData.words || [];
                currentPreferredClusters = parseInt(newData.preferred_clusters || 7);
            }
        } else {
            const data = await fetchMapData();
            allWords = data.words;
            currentPreferredClusters = parseInt(data.preferred_clusters || 7);
        }

        // Sync slider UI
        const slider = document.getElementById('cluster-count-slider');
        const display = document.getElementById('cluster-count-display');
        if (slider && !isGuest) {
            slider.value = currentPreferredClusters;
            display.textContent = currentPreferredClusters;
            const dynamicMax = Math.max(2, Math.min(15, allWords.length));
            slider.max = dynamicMax;
        }

        renderer.updateData(allWords);
        updateClusterDropdown(allWords);

        // Also update mobile cluster dropdown
        syncMobileClusterDropdown(allWords);

        const clusterSelect = document.getElementById('cluster-filter');
        clusterSelect.dispatchEvent(new Event('change'));

    } catch (err) {
        console.error("Failed to fetch map data:", err);
    }
}

function syncMobileClusterDropdown(allWords) {
    const mobileCluster = document.getElementById('m-cluster-filter');
    if (!mobileCluster) return;
    
    const desktopCluster = document.getElementById('cluster-filter');
    // Mirror desktop options
    mobileCluster.innerHTML = desktopCluster.innerHTML;
    mobileCluster.value = desktopCluster.value;
}

import { updateSettings } from './modules/api.js?v=3';

function setupSettingsModal() {
    const btnSettings = document.getElementById('btn-settings');
    if (!btnSettings) return;

    btnSettings.onclick = () => window.openModal('modal-settings');

    const slider = document.getElementById('cluster-count-slider');
    const display = document.getElementById('cluster-count-display');
    const confirmModal = document.getElementById('modal-cluster-confirm');
    const btnConfirm = document.getElementById('btn-confirm-cluster');
    const btnCancel = document.getElementById('btn-cancel-cluster');

    if (isGuest && document.getElementById('cluster-slider-container')) {
        document.getElementById('cluster-slider-container').style.display = 'none';
        return;
    }

    let pendingValue = currentPreferredClusters;

    slider.addEventListener('input', (e) => {
        display.textContent = e.target.value;
    });

    slider.addEventListener('change', (e) => {
        pendingValue = parseInt(e.target.value);
        if (pendingValue === currentPreferredClusters) return;
        confirmModal.style.display = 'flex';
    });

    btnConfirm.onclick = async () => {
        confirmModal.style.display = 'none';
        window.closeModal('modal-settings');
        try {
            await updateSettings({ preferred_clusters: pendingValue });
            await refreshMap();
            currentPreferredClusters = pendingValue;
        } catch (err) {
            alert("Erreur lors de la mise à jour des groupes : " + err.message);
            slider.value = currentPreferredClusters;
            display.textContent = currentPreferredClusters;
        }
    };

    btnCancel.onclick = () => {
        confirmModal.style.display = 'none';
        slider.value = currentPreferredClusters;
        display.textContent = currentPreferredClusters;
    };
}

function setupGlobalModals() {
    window.closeModal = (id) => {
        document.getElementById(id).style.display = 'none';
    };

    window.openModal = (id) => {
        document.getElementById(id).style.display = 'flex';
    };

    document.getElementById('btn-suggest').onclick = loadSuggestions;
    document.getElementById('btn-clear-component').onclick = () => clearComponentFilter(renderer, allWords);

    // Quiz quit confirmation logic
    window.requestCloseQuiz = () => {
        const questionStep = document.getElementById('quiz-step-question');
        if (questionStep && !questionStep.classList.contains('hidden')) {
            document.getElementById('modal-quit-confirm').style.display = 'flex';
        } else {
            window.closeModal('modal-quiz');
        }
    };

    window.confirmQuitQuiz = () => {
        document.getElementById('modal-quit-confirm').style.display = 'none';
        window.closeModal('modal-quiz');
        resetQuizModal();
    };

    window.cancelQuitQuiz = () => {
        document.getElementById('modal-quit-confirm').style.display = 'none';
    };
}

function setupReorientButton() {
    const reorientBtn = document.getElementById('btn-reorient');
    reorientBtn.addEventListener('click', () => {
        renderer.resetView();
        reorientBtn.classList.add('spin');
        reorientBtn.addEventListener('animationend', () => reorientBtn.classList.remove('spin'), { once: true });
    });
}

function exposeGlobals() {
    window.filterByComponent = (component) => filterByComponent(component, renderer, allWords);

    window.addSuggestedWord = (word) => {
        if (isGuest) return;
        window.closeModal('modal-suggestions');
        window.closeModal('modal-flashcard');
        window.openModal('modal-add-word');
        document.getElementById('add-thai').value = word;
        document.getElementById('add-thai').focus();
    };
}

// ==========================================
// Filter Sheet (Mobile Bottom Sheet)
// ==========================================
function setupFilterSheet() {
    const filterToggle = document.getElementById('btn-filter-toggle');
    const filterSheet = document.getElementById('filter-sheet');
    const filterOverlay = document.getElementById('filter-sheet-overlay');
    const btnDone = document.getElementById('btn-filter-done');
    const btnReset = document.getElementById('btn-filter-reset');

    if (!filterToggle || !filterSheet) return;

    // Map of desktop <-> mobile filter pairs
    const filterPairs = [
        ['cluster-filter', 'm-cluster-filter'],
        ['type-filter', 'm-type-filter'],
        ['add-date-filter', 'm-add-date-filter'],
        ['review-date-filter', 'm-review-date-filter'],
        ['srs-level-filter', 'm-srs-level-filter'],
    ];

    function openFilterSheet() {
        // Sync mobile filters from desktop state
        filterPairs.forEach(([desktopId, mobileId]) => {
            const desktop = document.getElementById(desktopId);
            const mobile = document.getElementById(mobileId);
            if (desktop && mobile) {
                // Sync options for cluster filter
                if (desktopId === 'cluster-filter') {
                    mobile.innerHTML = desktop.innerHTML;
                }
                mobile.value = desktop.value;
            }
        });

        filterOverlay.classList.add('active');
        // Small delay for CSS transition
        requestAnimationFrame(() => {
            filterSheet.style.display = 'block';
            requestAnimationFrame(() => {
                filterSheet.classList.add('active');
            });
        });
    }

    function closeFilterSheet() {
        filterSheet.classList.remove('active');
        filterOverlay.classList.remove('active');
        setTimeout(() => {
            filterSheet.style.display = 'none';
        }, 350);
    }

    function applyMobileFilters() {
        // Copy mobile filter values to desktop filters and trigger change
        filterPairs.forEach(([desktopId, mobileId]) => {
            const desktop = document.getElementById(desktopId);
            const mobile = document.getElementById(mobileId);
            if (desktop && mobile) {
                desktop.value = mobile.value;
            }
        });

        // Trigger the filter update via desktop controls
        document.getElementById('cluster-filter').dispatchEvent(new Event('change'));
        
        // Update filter badge
        updateFilterBadge();

        closeFilterSheet();
    }

    function resetFilters() {
        filterPairs.forEach(([desktopId, mobileId]) => {
            const desktop = document.getElementById(desktopId);
            const mobile = document.getElementById(mobileId);
            if (desktop) desktop.value = 'all';
            if (mobile) mobile.value = 'all';
        });

        document.getElementById('cluster-filter').dispatchEvent(new Event('change'));
        updateFilterBadge();
        closeFilterSheet();
    }

    filterToggle.addEventListener('click', openFilterSheet);
    filterOverlay.addEventListener('click', closeFilterSheet);
    btnDone.addEventListener('click', applyMobileFilters);
    btnReset.addEventListener('click', resetFilters);
}

function updateFilterBadge() {
    const badge = document.getElementById('filter-badge');
    if (!badge) return;

    const filters = ['cluster-filter', 'type-filter', 'add-date-filter', 'review-date-filter', 'srs-level-filter'];
    const hasActive = filters.some(id => {
        const el = document.getElementById(id);
        return el && el.value !== 'all';
    });

    badge.style.display = hasActive ? 'block' : 'none';
}

// ==========================================
// Bottom Action Bar (Mobile)
// ==========================================
function setupBottomActionBar() {
    const mobAdd = document.getElementById('mob-btn-add-word');
    const mobQuiz = document.getElementById('mob-btn-quiz');
    const mobSuggest = document.getElementById('mob-btn-suggest');
    const mobSettings = document.getElementById('mob-btn-settings');

    if (mobAdd) {
        mobAdd.onclick = () => {
            document.getElementById('btn-add-word').click();
        };
    }

    if (mobQuiz) {
        mobQuiz.onclick = () => {
            document.getElementById('btn-quiz').click();
        };
    }

    if (mobSuggest) {
        mobSuggest.onclick = () => {
            document.getElementById('btn-suggest').click();
        };
    }

    if (mobSettings) {
        mobSettings.onclick = () => {
            window.openModal('modal-settings');
        };
    }
}

function setupProfileDropdown() {
    const toggle = document.getElementById('user-dropdown-toggle');
    const menu = document.getElementById('user-dropdown-menu');

    if (toggle && menu) {
        toggle.addEventListener('click', (e) => {
            e.stopPropagation();
            menu.classList.toggle('hidden');
        });

        document.addEventListener('click', (e) => {
            if (!menu.classList.contains('hidden') && !toggle.contains(e.target)) {
                menu.classList.add('hidden');
            }
        });
    }
}

function setupGuestMode() {
    // Show Preview Banner
    document.getElementById('preview-banner').classList.remove('hidden');

    // Disable restricted buttons (desktop + mobile)
    const restrictedButtons = ['btn-add-word', 'btn-suggest', 'btn-quiz', 'mob-btn-add-word', 'mob-btn-quiz', 'mob-btn-suggest'];
    restrictedButtons.forEach(id => {
        const btn = document.getElementById(id);
        if (btn) {
            btn.disabled = true;
            btn.style.opacity = '0.4';
            btn.style.cursor = 'not-allowed';
            btn.title = "Inscrivez-vous pour utiliser cette fonctionnalité";

            btn.onclick = (e) => {
                e.preventDefault();
                e.stopPropagation();
            };
        }
    });
}
