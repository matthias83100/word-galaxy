import { speak } from './utils.js';
import { deleteWord, updateWord } from './api.js';

let currentWord = null;
let cachedAllWords = null;
let refreshCallback = null;
let isEditMode = false;
let localActiveMeaningIndex = 0;
let isGuestMode = false;

export function showFlashcard(wordInfo, allWords, onRefresh, guestMode = false) {
    if (!wordInfo || !wordInfo.word) return;

    currentWord = wordInfo;
    cachedAllWords = allWords;
    refreshCallback = onRefresh;
    isEditMode = false;
    isGuestMode = guestMode;
    localActiveMeaningIndex = wordInfo.active_meaning_index || 0;

    renderFlashcard(allWords);
    document.getElementById('modal-flashcard').style.display = 'flex';
}

function getMeanings() {
    const info = currentWord.flashcard_infos || {};
    if (info.meanings && info.meanings.length > 0) {
        return info.meanings;
    }
    // Fallback: wrap info itself as a single meaning
    return [info];
}

function renderFlashcard(allWords) {
    const info = currentWord.flashcard_infos || {};
    const meanings = getMeanings();
    const totalMeanings = meanings.length;

    // Clamp index
    if (localActiveMeaningIndex >= totalMeanings) localActiveMeaningIndex = 0;
    if (localActiveMeaningIndex < 0) localActiveMeaningIndex = totalMeanings - 1;

    const activeMeaning = meanings[localActiveMeaningIndex];
    const content = document.getElementById('flashcard-content');

    // --- Meaning Navigation (Prev/Next Buttons) ---
    let switcherHtml = '';
    if (totalMeanings > 1) {
        switcherHtml = `
            <div class="meaning-switcher">
                <button class="meaning-nav-btn" id="btn-prev-meaning" ${localActiveMeaningIndex === 0 ? 'disabled' : ''}>
                    ← Précédent
                </button>
                <span class="meaning-counter">Signification ${localActiveMeaningIndex + 1} sur ${totalMeanings}</span>
                <button class="meaning-nav-btn" id="btn-next-meaning" ${localActiveMeaningIndex === totalMeanings - 1 ? 'disabled' : ''}>
                    Suivant →
                </button>
            </div>
        `;
    }

    // --- Example Sentence ---
    let sentenceHtml = '';
    if (!isEditMode && activeMeaning.example_thai && activeMeaning.tokenized_thai && activeMeaning.tokenized_thai.length > 0) {
        const userWordSet = new Set((allWords || []).map(w => w.word?.thai).filter(Boolean));
        const coloredWords = activeMeaning.tokenized_thai.map(w => {
            const isKnown = userWordSet.has(w);
            const color = isKnown ? '#33FF57' : '#FF5733';
            return `<span style="color: ${color}; font-weight: bold; cursor: pointer; margin: 0 2px;" title="${isKnown ? 'Déjà dans la liste' : 'Cliquer pour ajouter'}" onclick="event.stopPropagation(); window.addSuggestedWord('${w}')">${w}</span>`;
        }).join(' ');

        sentenceHtml = `
            <div class="flashcard-detail" style="text-align: center; margin-top: 20px; border-top: 1px solid rgba(255,255,255,0.1); padding-top: 20px;">
                <p style="margin-bottom: 10px; color: #aaa; font-size: 0.8rem; text-transform: uppercase;">Phrase d'exemple</p>
                <div style="font-size: 1.25rem; margin-bottom: 12px; color: var(--accent-blue); font-weight: 600;">${activeMeaning.example_french || ''}</div>
                <div style="font-size: 1.5rem; margin-bottom: 8px; line-height: 1.6;">
                    ${coloredWords}
                    <button class="audio-btn" id="btn-audio-sentence">🔊</button>
                </div>
                <div style="color: rgba(255,255,255,0.5); font-style: italic; font-size: 0.95rem; margin-top: 5px;">${activeMeaning.romanized_thai ? activeMeaning.romanized_thai.join(' ') : ''}</div>
            </div>
        `;
    } else if (isEditMode) {
        sentenceHtml = `
            <div class="flashcard-detail" style="text-align: left; margin-top: 20px; border-top: 1px solid rgba(255,255,255,0.1); padding-top: 20px;">
                <p style="color: #aaa; font-size: 0.7rem; text-transform: uppercase; margin-bottom: 5px;">Modifier la phrase pour la signification ${localActiveMeaningIndex + 1}</p>
                <input type="text" id="edit-french-sentence" class="flashcard-edit-input" value="${activeMeaning.example_french || ''}" placeholder="Phrase en français">
                <input type="text" id="edit-thai-sentence" class="flashcard-edit-input" style="margin-top: 10px;" value="${activeMeaning.example_thai || ''}" placeholder="Phrase en thaï">
            </div>
        `;
    }

    // --- Components ---
    let componentsHtml = '';
    if (!isEditMode && activeMeaning.components && activeMeaning.components.length > 0) {
        // Handle both formats: array of objects [{word_thai, meaning_french}] or legacy array of arrays
        const isObjectFormat = activeMeaning.components[0] && typeof activeMeaning.components[0] === 'object' && !Array.isArray(activeMeaning.components[0]);

        if (isObjectFormat) {
            componentsHtml = `
                <div class="flashcard-detail">
                    <p><strong>Composants Sémantiques :</strong></p>
                    ${activeMeaning.components.map(c => `<span class="component-tag clickable" onclick="event.stopPropagation(); window.filterByComponent('${c.word_thai}')">${c.word_thai} (${c.meaning_french})</span>`).join('')}
                </div>
            `;
        } else if (Array.isArray(activeMeaning.components[0])) {
            // Legacy format: [[thai1, thai2], [french1, french2]]
            const parts = activeMeaning.components[0] || [];
            const trans = activeMeaning.components[1] || [];
            componentsHtml = `
                <div class="flashcard-detail">
                    <p><strong>Composants Sémantiques :</strong></p>
                    ${parts.map((p, i) => `<span class="component-tag clickable" onclick="event.stopPropagation(); window.filterByComponent('${p}')">${p} (${trans[i] || ''})</span>`).join('')}
                </div>
            `;
        }
    }

    if (!componentsHtml && !isEditMode) {
        const thai = currentWord.word.thai;
        const french = activeMeaning.meaning_french || activeMeaning.meaning || 'N/A';
        componentsHtml = `
            <div class="flashcard-detail">
                <p><strong>Composants Sémantiques :</strong></p>
                <span class="component-tag clickable" onclick="event.stopPropagation(); window.filterByComponent('${thai}')">${thai} (${french})</span>
            </div>
        `;
    }

    // --- Action buttons (only for logged-in users) ---
    let actionsHtml = '';
    if (!isGuestMode) {
        actionsHtml = `
            <div class="flashcard-actions">
                <button class="flashcard-action-btn delete" onclick="window.requestDeleteWord()">🗑️ Supprimer</button>
                <button class="flashcard-action-btn edit" id="btn-toggle-edit" onclick="window.toggleFlashcardEdit()">
                    ${isEditMode ? '💾 Enregistrer' : '✏️ Modifier'}
                </button>
            </div>
        `;
    }

    content.innerHTML = `
        ${switcherHtml}
        <div class="word-thai">
            ${currentWord.word.thai}
            <button class="audio-btn" id="btn-audio-word">🔊</button>
        </div>
        
        <div class="flashcard-main-info">
            ${isEditMode ?
            `<input type="text" id="edit-romanization" class="flashcard-edit-input" value="${info.romanization || ''}" placeholder="Romanisation">` :
            `<div class="romanization">${info.romanization || ''}</div>`
            }
            
            ${isEditMode ?
            `<input type="text" id="edit-french" class="flashcard-edit-input" style="margin-top: 10px; font-size: 1.5rem;" value="${activeMeaning.meaning_french || activeMeaning.meaning || ''}" placeholder="Traduction en français">` :
            `<div class="translation">${activeMeaning.meaning_french || activeMeaning.meaning || 'Aucune traduction'}</div>`
            }
        </div>

        <div class="flashcard-detail">
            <p><strong>Type :</strong> 
                ${isEditMode ?
            `<input type="text" id="edit-word-type" class="flashcard-edit-input" style="width: 120px;" value="${activeMeaning.word_type || ''}" placeholder="Type">` :
            (activeMeaning.word_type || 'Inconnu')
            }
            </p>
        </div>

        ${sentenceHtml}
        ${componentsHtml}
        ${actionsHtml}
    `;

    attachListeners();
}

// Global exposure for flashcard meaning switching
window.switchMeaning = async (index) => {
    if (isEditMode) return;
    localActiveMeaningIndex = index;
    renderFlashcard(cachedAllWords);

    // Save to DB only for logged-in users
    if (!isGuestMode && index !== currentWord.active_meaning_index) {
        try {
            await updateWord(currentWord.id, { active_meaning_index: index });
            currentWord.active_meaning_index = index;
            if (cachedAllWords) {
                const idx = cachedAllWords.findIndex(w => w.id === currentWord.id);
                if (idx !== -1) cachedAllWords[idx].active_meaning_index = index;
            }
        } catch (e) {
            console.warn("Could not save preferred meaning state", e);
        }
    }
};

function attachListeners() {
    // Audio buttons
    const btnWord = document.getElementById('btn-audio-word');
    if (btnWord) {
        btnWord.onclick = async (e) => {
            e.stopPropagation();
            btnWord.classList.add('playing');
            try {
                await speak(currentWord.word.thai);
            } finally {
                btnWord.classList.remove('playing');
            }
        };
    }

    const btnSentence = document.getElementById('btn-audio-sentence');
    if (btnSentence) {
        btnSentence.onclick = async (e) => {
            e.stopPropagation();
            btnSentence.classList.add('playing');
            try {
                const meanings = getMeanings();
                const active = meanings[localActiveMeaningIndex];
                await speak(active.example_thai || '');
            } finally {
                btnSentence.classList.remove('playing');
            }
        };
    }

    // Navigation buttons
    const btnPrev = document.getElementById('btn-prev-meaning');
    if (btnPrev) {
        btnPrev.onclick = (e) => {
            e.stopPropagation();
            if (localActiveMeaningIndex > 0) {
                window.switchMeaning(localActiveMeaningIndex - 1);
            }
        };
    }

    const btnNext = document.getElementById('btn-next-meaning');
    if (btnNext) {
        btnNext.onclick = (e) => {
            e.stopPropagation();
            const meanings = getMeanings();
            if (localActiveMeaningIndex < meanings.length - 1) {
                window.switchMeaning(localActiveMeaningIndex + 1);
            }
        };
    }
}

window.requestDeleteWord = () => {
    const meanings = getMeanings();
    if (meanings.length > 1) {
        document.getElementById('delete-word-actions-single').style.display = 'none';
        document.getElementById('delete-word-actions-multimeaning').style.display = 'flex';
        document.getElementById('delete-word-message').innerText = "Ce mot a plusieurs significations. Voulez-vous supprimer uniquement la signification actuelle, ou le mot entier ?";
    } else {
        document.getElementById('delete-word-actions-multimeaning').style.display = 'none';
        document.getElementById('delete-word-actions-single').style.display = 'flex';
        document.getElementById('delete-word-message').innerText = "Êtes-vous sûr de vouloir supprimer ce mot de votre galaxie ? Cette action ne peut pas être annulée.";
    }
    document.getElementById('modal-delete-confirm').style.display = 'flex';
};

window.confirmDeleteWord = async () => {
    const btn = document.querySelector('#modal-delete-confirm button:first-child');
    const originalText = btn.innerText;

    try {
        btn.disabled = true;
        btn.innerText = "Suppression... ⏳";

        await deleteWord(currentWord.id);
        document.getElementById('modal-delete-confirm').style.display = 'none';
        window.closeModal('modal-flashcard');
        if (refreshCallback) await refreshCallback();
    } catch (err) {
        alert("Échec de la suppression du mot : " + err.message);
    } finally {
        btn.disabled = false;
        btn.innerText = originalText;
    }
};

window.confirmDeleteMeaning = async () => {
    const btn = document.querySelector('#delete-word-actions-multimeaning button:first-child');
    const originalText = btn.innerText;

    try {
        btn.disabled = true;
        btn.innerText = "Deleting... ⏳";
        
        const meanings = getMeanings();
        const meaningToDelete = meanings[localActiveMeaningIndex];
        const delId = meaningToDelete ? meaningToDelete.id : null;

        meanings.splice(localActiveMeaningIndex, 1);
        const info = currentWord.flashcard_infos || {};
        info.meanings = meanings;
        let newIndex = localActiveMeaningIndex;
        if (newIndex >= meanings.length) newIndex = meanings.length - 1;
        if (newIndex < 0) newIndex = 0;
        
        const updateData = { flashcard_infos: info, active_meaning_index: newIndex };
        if (delId) updateData.delete_meaning_id = delId;
        
        const updatedUwi = await updateWord(currentWord.id, updateData);
        if (cachedAllWords) {
            const idx = cachedAllWords.findIndex(w => w.id === currentWord.id);
            if (idx !== -1) cachedAllWords[idx] = updatedUwi;
        }
        currentWord = updatedUwi;
        localActiveMeaningIndex = newIndex;
        
        document.getElementById('modal-delete-confirm').style.display = 'none';
        renderFlashcard(cachedAllWords);
        if (refreshCallback) await refreshCallback(cachedAllWords);
    } catch (err) {
        alert("Échec de la suppression de la signification : " + err.message);
    } finally {
        btn.disabled = false;
        btn.innerText = originalText;
    }
};

window.cancelDeleteWord = () => {
    document.getElementById('modal-delete-confirm').style.display = 'none';
};

window.toggleFlashcardEdit = async () => {
    if (isEditMode) {
        const btn = document.getElementById('btn-toggle-edit');
        const originalText = btn.innerText;

        const info = currentWord.flashcard_infos || {};
        const meanings = getMeanings();
        if (meanings[localActiveMeaningIndex]) {
            meanings[localActiveMeaningIndex].meaning_french = document.getElementById('edit-french').value;
            meanings[localActiveMeaningIndex].word_type = document.getElementById('edit-word-type').value;
            meanings[localActiveMeaningIndex].example_french = document.getElementById('edit-french-sentence').value;
            meanings[localActiveMeaningIndex].example_thai = document.getElementById('edit-thai-sentence').value;
        }
        info.romanization = document.getElementById('edit-romanization').value;
        info.meanings = meanings;

        try {
            btn.disabled = true;
            btn.innerText = "Enregistrement...";

            const updatedUwi = await updateWord(currentWord.id, { flashcard_infos: info, active_meaning_index: localActiveMeaningIndex });

            if (cachedAllWords) {
                const idx = cachedAllWords.findIndex(w => w.id === currentWord.id);
                if (idx !== -1) cachedAllWords[idx] = updatedUwi;
            }

            currentWord = updatedUwi;
            isEditMode = false;

            if (refreshCallback) await refreshCallback(cachedAllWords);
            renderFlashcard(cachedAllWords);
        } catch (err) {
            alert("Échec de la mise à jour du mot : " + err.message);
            btn.disabled = false;
            btn.innerText = originalText;
        }
    } else {
        isEditMode = true;
        renderFlashcard(cachedAllWords);
    }
};
