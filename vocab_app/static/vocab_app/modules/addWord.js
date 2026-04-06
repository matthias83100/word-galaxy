import { fetchSearchWord, fetchPreviewFlashcard, postAddWord } from './api.js';

let cachedSearchData = null;
let cachedPreviewData = null;
let allSystemMeanings = [];

export function setupAddWordListeners(refreshCallback) {
    document.getElementById('btn-add-word').onclick = () => {
        resetAddWordModal();
        document.getElementById('modal-add-word').style.display = 'flex';
    };
    document.getElementById('btn-search-meanings').onclick = handleSearchMeanings;
    document.getElementById('btn-back-to-input-1').onclick = showInputStep;
    document.getElementById('btn-generate-preview').onclick = handleGeneratePreview;
    document.getElementById('btn-back-to-select').onclick = showSelectStep;
    document.getElementById('btn-confirm-add').onclick = () => handleConfirmAdd(refreshCallback);
}

function resetAddWordModal() {
    document.getElementById('add-thai').value = '';
    cachedSearchData = null;
    cachedPreviewData = null;
    allSystemMeanings = [];
    showInputStep();
}

function showInputStep() {
    document.getElementById('add-step-input').classList.remove('hidden');
    document.getElementById('add-step-select-meanings').classList.add('hidden');
    document.getElementById('add-step-review').classList.add('hidden');
}

function showSelectStep() {
    document.getElementById('add-step-input').classList.add('hidden');
    document.getElementById('add-step-select-meanings').classList.remove('hidden');
    document.getElementById('add-step-review').classList.add('hidden');
}

function showReviewStep() {
    document.getElementById('add-step-input').classList.add('hidden');
    document.getElementById('add-step-select-meanings').classList.add('hidden');
    document.getElementById('add-step-review').classList.remove('hidden');
}

async function handleSearchMeanings() {
    const thai = document.getElementById('add-thai').value;
    if (!thai) return alert("Le mot thaï est requis");

    const btn = document.getElementById('btn-search-meanings');
    btn.disabled = true;
    btn.textContent = "Recherche...";

    try {
        cachedSearchData = await fetchSearchWord(thai);
        allSystemMeanings = cachedSearchData.meanings || [];
        renderMeaningsList();
        showSelectStep();
    } catch (err) {
        console.error(err);
        alert(err.message || "Erreur lors de la recherche du mot");
    } finally {
        btn.disabled = false;
        btn.textContent = "Rechercher les significations";
    }
}

function renderMeaningsList() {
    const container = document.getElementById('meanings-list-container');
    container.innerHTML = '';
    
    if (allSystemMeanings.length === 0) {
        container.innerHTML = '<p>Aucune signification trouvée. Essayez un autre mot.</p>';
        return;
    }

    allSystemMeanings.forEach((m, idx) => {
        let frenchStr = m.meaning_french || m.meaning || 'Inconnu';
        let typeStr = m.word_type || 'Inconnu';
        
        const div = document.createElement('div');
        div.style.padding = "10px";
        div.style.background = "rgba(255,255,255,0.05)";
        div.style.borderRadius = "8px";
        div.innerHTML = `
            <label style="display:flex; align-items:center; gap:10px; cursor:pointer;">
                <input type="checkbox" class="meaning-checkbox" data-index="${idx}" checked>
                <strong>${frenchStr}</strong> <span style="color:#aaa; font-size:0.8rem;">(${typeStr})</span>
            </label>
            <input type="text" class="meaning-custom" data-index="${idx}" placeholder="Traduction personnalisée optionnelle..." style="margin-top:8px; width:100%; padding:8px; background:rgba(0,0,0,0.2); border:1px solid rgba(255,255,255,0.2); border-radius:4px; color:white;">
            <input type="text" class="meaning-sentence-custom" data-index="${idx}" placeholder="Phrase en français optionnelle..." style="margin-top:8px; width:100%; padding:8px; background:rgba(0,0,0,0.2); border:1px solid rgba(255,255,255,0.2); border-radius:4px; color:white;">
        `;
        container.appendChild(div);
    });
}

async function handleGeneratePreview() {
    const thai = document.getElementById('add-thai').value;
    const checkboxes = document.querySelectorAll('.meaning-checkbox:checked');
    if (checkboxes.length === 0) return alert("Veuillez sélectionner au moins une signification");

    const selectedMeanings = [];
    checkboxes.forEach(cb => {
        const idx = cb.getAttribute('data-index');
        const customInput = document.querySelector(`.meaning-custom[data-index="${idx}"]`);
        const customSentenceInput = document.querySelector(`.meaning-sentence-custom[data-index="${idx}"]`);
        const originalMeaning = allSystemMeanings[idx];
        
        const finalMeaning = { ...originalMeaning };
        if (customInput && customInput.value.trim()) {
            finalMeaning.meaning_french = customInput.value.trim();
        } else {
            finalMeaning.meaning_french = finalMeaning.meaning_french || finalMeaning.meaning;
        }
        if (customSentenceInput && customSentenceInput.value.trim()) {
            finalMeaning.example_french = customSentenceInput.value.trim();
        }
        selectedMeanings.push(finalMeaning);
    });

    const btn = document.getElementById('btn-generate-preview');
    btn.disabled = true;
    btn.textContent = "Génération...";

    try {
        cachedPreviewData = await fetchPreviewFlashcard({ thai, selected_meanings: selectedMeanings, romanization: cachedSearchData.romanization });
        
        const previewContainer = document.getElementById('review-flashcard-preview-container');
        previewContainer.innerHTML = `
            <div style="margin-bottom: 20px;">
                <h3 style="margin-top:0; margin-bottom: 5px;">${thai}</h3>
                <input type="text" id="review-global-romanization" value="${cachedPreviewData.romanization || ''}" placeholder="Romanisation (globale)" style="width:100%; padding:8px; background:rgba(0,0,0,0.2); border:1px solid rgba(255,255,255,0.2); border-radius:4px; color:white;">
            </div>
        `;
        
        cachedPreviewData.meanings.forEach((m, idx) => {
            let componentsHtml = '';
            if (m.components && m.components.length > 0) {
                componentsHtml = `<div style="margin-bottom: 15px; padding: 10px; background: rgba(255,255,255,0.05); border-radius: 4px;">
                    <strong style="font-size: 0.9em; display: block; margin-bottom: 5px;">Composants :</strong>
                    ${m.components.map(c => `
                        <div style="display: flex; gap: 10px; font-size: 0.85em; margin-bottom: 3px;">
                            <span style="color: var(--accent-blue);">${c.word_thai}</span>
                            <span>=</span>
                            <span>${c.meaning_french}</span>
                        </div>
                    `).join('')}
                </div>`;
            }

             previewContainer.innerHTML += `
                <div style="background: rgba(0,0,0,0.2); padding: 15px; border-radius: 6px; margin-bottom: 15px; border: 1px solid rgba(255,255,255,0.1);">
                   <h4 style="margin-top:0; margin-bottom: 10px; color: var(--accent-blue);">Signification ${idx+1}</h4>
                   
                   <div style="display: flex; gap: 10px; margin-bottom: 10px;">
                       <select class="review-word-type" data-index="${idx}" style="width: 30%; padding:8px; background:rgba(0,0,0,0.3); border:1px solid rgba(255,255,255,0.2); border-radius:4px; color:white;">
                           ${['Verbe', 'Nom', 'Adjectif', 'Adverbe', 'Pronom', 'Autres'].map(type => 
                               `<option value="${type}" ${m.word_type === type ? 'selected' : ''}>${type}</option>`
                           ).join('')}
                       </select>
                       <input type="text" class="review-meaning-french" data-index="${idx}" value="${m.meaning_french || m.meaning || ''}" placeholder="Signification en français" style="flex: 1; padding:8px; background:rgba(0,0,0,0.3); border:1px solid rgba(255,255,255,0.2); border-radius:4px; color:white;">
                   </div>

                   ${componentsHtml}
                   
                   <div style="margin-bottom: 10px;">
                       <label style="font-size: 0.8em; color: #aaa;">Exemple (Français) :</label>
                       <textarea class="review-example-french" data-index="${idx}" placeholder="Phrase d'exemple optionnelle..." style="width:100%; padding:8px; background:rgba(0,0,0,0.3); border:1px solid rgba(255,255,255,0.2); border-radius:4px; color:white; min-height: 50px;">${m.example_french || ''}</textarea>
                   </div>
                   
                   <div style="margin-bottom: 10px;">
                       <label style="font-size: 0.8em; color: #aaa;">Exemple (Thaï) :</label>
                       <textarea class="review-example-thai" data-index="${idx}" placeholder="Se traduit par..." style="width:100%; padding:8px; background:rgba(0,0,0,0.3); border:1px solid rgba(255,255,255,0.2); border-radius:4px; color:white; min-height: 50px;">${m.example_thai || ''}</textarea>
                   </div>
                </div>
             `;
        });

        showReviewStep();
    } catch (err) {
        console.error(err);
        alert(err.message || "Erreur lors de la génération de l'aperçu");
    } finally {
        btn.disabled = false;
        btn.textContent = "Générer la Flashcard";
    }
}

async function handleConfirmAdd(refreshCallback) {
    const thai = document.getElementById('add-thai').value;
    const btn = document.getElementById('btn-confirm-add');

    btn.disabled = true;
    btn.textContent = "Enregistrement...";

    // Harvest data from the review inputs before saving
    if (cachedPreviewData) {
        const romanizationInput = document.getElementById('review-global-romanization');
        if (romanizationInput) {
            cachedPreviewData.romanization = romanizationInput.value.trim();
        }

        cachedPreviewData.meanings.forEach((m, idx) => {
            const typeInput = document.querySelector(`.review-word-type[data-index="${idx}"]`);
            const meaningInput = document.querySelector(`.review-meaning-french[data-index="${idx}"]`);
            const exFrInput = document.querySelector(`.review-example-french[data-index="${idx}"]`);
            const exThInput = document.querySelector(`.review-example-thai[data-index="${idx}"]`);

            if (typeInput) m.word_type = typeInput.value;
            if (meaningInput) m.meaning_french = meaningInput.value.trim();
            if (exFrInput) m.example_french = exFrInput.value.trim();
            if (exThInput) m.example_thai = exThInput.value.trim();
        });
    }

    try {
        await postAddWord({ 
             thai, 
             flashcard_infos: cachedPreviewData, 
             all_system_meanings: allSystemMeanings,
             active_meaning_index: 0
        });
        document.getElementById('modal-add-word').style.display = 'none';
        resetAddWordModal();
        if (refreshCallback) await refreshCallback();
    } catch (err) {
        console.error(err);
        alert(err.message || "Échec de l'ajout du mot");
    } finally {
        btn.disabled = false;
        btn.textContent = "Confirmer & Ajouter";
    }
}
