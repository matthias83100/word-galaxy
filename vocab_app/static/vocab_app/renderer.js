import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { CSS2DRenderer, CSS2DObject } from 'three/addons/renderers/CSS2DRenderer.js';

export class GalaxyRenderer {
    constructor(containerId) {
        this.container = document.getElementById(containerId);
        this.scene = null;
        this.camera = null;
        this.renderer = null;
        this.labelRenderer = null;
        this.controls = null;
        this.labels = [];
        this.wordsData = [];
        this.scaleFactor = 400;

        // Initial "north" orientation
        this.initialCameraPos = new THREE.Vector3(0, 200, 900);
        this.initialTarget = new THREE.Vector3(0, 0, 0);
        this._resetting = false;
        this._resetAlpha = 0;

        this.onWordClick = null; // Callback for when a word is clicked

        // Gesture detection thresholds (Google Earth-style)
        this._TAP_MAX_DURATION = 350;  // ms — short tap threshold
        this._TAP_MAX_DISTANCE = 15;   // px — max movement for a tap

        this.init();
        this.animate();
    }

    init() {
        this.scene = new THREE.Scene();
        this.scene.background = new THREE.Color(0x050510);
        this.scene.fog = new THREE.FogExp2(0x050510, 0.0015);

        this.camera = new THREE.PerspectiveCamera(45, window.innerWidth / window.innerHeight, 1, 5000);
        this.camera.position.set(0, 200, 900);

        // Stars
        const geometry = new THREE.BufferGeometry();
        const vertices = [];
        for (let i = 0; i < 3000; i++) {
            vertices.push(THREE.MathUtils.randFloatSpread(4000));
            vertices.push(THREE.MathUtils.randFloatSpread(4000));
            vertices.push(THREE.MathUtils.randFloatSpread(4000));
        }
        geometry.setAttribute('position', new THREE.Float32BufferAttribute(vertices, 3));
        const particles = new THREE.Points(geometry, new THREE.PointsMaterial({ color: 0x888888, size: 2 }));
        this.scene.add(particles);

        // Reference Sphere
        const sphereGeo = new THREE.SphereGeometry(this.scaleFactor, 32, 32);
        const sphereMat = new THREE.MeshBasicMaterial({ color: 0x4444ff, wireframe: true, transparent: true, opacity: 0.03 });
        this.scene.add(new THREE.Mesh(sphereGeo, sphereMat));

        // Renderer
        this.renderer = new THREE.WebGLRenderer({ antialias: true });
        this.renderer.setPixelRatio(window.devicePixelRatio);
        this.renderer.setSize(window.innerWidth, window.innerHeight);
        this.container.appendChild(this.renderer.domElement);

        // Label Renderer
        this.labelRenderer = new CSS2DRenderer();
        this.labelRenderer.setSize(window.innerWidth, window.innerHeight);
        this.labelRenderer.domElement.style.position = 'absolute';
        this.labelRenderer.domElement.style.top = '0px';
        this.labelRenderer.domElement.style.pointerEvents = 'auto'; // Catch all pointer events
        this.labelRenderer.domElement.style.zIndex = '1';
        this.container.appendChild(this.labelRenderer.domElement);

        this.renderer.domElement.style.position = 'absolute';
        this.renderer.domElement.style.top = '0px';
        this.renderer.domElement.style.zIndex = '0';
        this.renderer.domElement.style.pointerEvents = 'none';

        // Controls - Attach to labelRenderer.domElement (the interactive layer)
        this.controls = new OrbitControls(this.camera, this.labelRenderer.domElement);
        this.controls.enableDamping = true;
        this.controls.dampingFactor = 0.05;
        this.controls.minDistance = 100;
        this.controls.maxDistance = 2000;
        this.controls.autoRotate = true;
        this.controls.autoRotateSpeed = 0.5;

        window.addEventListener('resize', () => this.onWindowResize());
    }

    /**
     * Attach Google Earth-style gesture handling to a word label element.
     * - Short tap (< 350ms, < 15px movement) → word click
     * - Long press or drag → bubbles naturally to OrbitControls for globe rotation
     */
    _attachGesture(div, item) {
        const getPos = (e) => {
            if (e.touches && e.touches.length > 0) {
                return { x: e.touches[0].clientX, y: e.touches[0].clientY };
            }
            return { x: e.clientX, y: e.clientY };
        };

        div.addEventListener('pointerdown', (downEvent) => {
            const startPos = getPos(downEvent);
            const startTime = Date.now();
            const startX = startPos.x;
            const startY = startPos.y;
            let isDragging = false;

            const onMove = (moveEvent) => {
                const mPos = getPos(moveEvent);
                const dx = mPos.x - startX;
                const dy = mPos.y - startY;
                const dist = Math.sqrt(dx * dx + dy * dy);

                if (dist > this._TAP_MAX_DISTANCE) {
                    isDragging = true;
                }
            };

            const onUp = (upEvent) => {
                const elapsed = Date.now() - startTime;
                
                // Short tap with no movement → word click
                if (!isDragging && elapsed < this._TAP_MAX_DURATION) {
                    if (this.onWordClick) {
                        this.onWordClick(item);
                    }
                }

                // Cleanup listeners
                window.removeEventListener('pointermove', onMove);
                window.removeEventListener('pointerup', onUp);
                window.removeEventListener('pointercancel', onUp);
            };

            // Bind to window to catch events even if OrbitControls captures the pointer
            window.addEventListener('pointermove', onMove);
            window.addEventListener('pointerup', onUp);
            window.addEventListener('pointercancel', onUp);
        });
    }

    onWindowResize() {
        this.camera.aspect = window.innerWidth / window.innerHeight;
        this.camera.updateProjectionMatrix();
        this.renderer.setSize(window.innerWidth, window.innerHeight);
        this.labelRenderer.setSize(window.innerWidth, window.innerHeight);
    }

    animate() {
        requestAnimationFrame(() => this.animate());

        // Smooth reset animation
        if (this._resetting) {
            this._resetAlpha += 0.03;
            const t = Math.min(this._resetAlpha, 1);
            const ease = t * (2 - t); // ease-out quad
            this.camera.position.lerpVectors(this._resetFrom, this.initialCameraPos, ease);
            this.controls.target.lerpVectors(this._resetTargetFrom, this.initialTarget, ease);
            if (t >= 1) {
                this._resetting = false;
                this.controls.autoRotate = true;
            }
        }

        this.controls.update();

        // Distance-based opacity
        const sphereRadius = this.scaleFactor;
        const camDist = this.camera.position.length();
        const minDist = Math.max(0, camDist - sphereRadius);
        const maxDist = camDist + sphereRadius;
        const range = maxDist - minDist;

        this.labels.forEach(label => {
            const dist = label.position.distanceTo(this.camera.position);
            let normDist = (dist - minDist) / (range || 1);
            let opacity = 1.0 - Math.pow(normDist, 1.5);
            opacity = Math.max(0.1, Math.min(1.0, opacity));
            label.element.style.opacity = opacity;
        });

        this.renderer.render(this.scene, this.camera);
        this.labelRenderer.render(this.scene, this.camera);
    }

    resetView() {
        this._resetFrom = this.camera.position.clone();
        this._resetTargetFrom = this.controls.target.clone();
        this._resetAlpha = 0;
        this._resetting = true;
        this.controls.autoRotate = false; // pause during animation
    }

    updateData(wordsData, filters = { cluster: 'all', type: 'all', addDate: 'all', reviewDate: 'all', srsLevel: 'all', colorMapping: 'cluster', component: null, search: '' }) {
        console.log("Updating Galaxy with words:", wordsData.length);
        this.wordsData = wordsData;

        // Remove existing labels
        this.labels.forEach(l => this.scene.remove(l));
        this.labels = [];

        const stringToColor = (str) => {
            if (!str) return '#aaaaaa';
            let hash = 0;
            for (let i = 0; i < str.length; i++) {
                hash = str.charCodeAt(i) + ((hash << 5) - hash);
            }
            const h = Math.abs((hash * 137.508) % 360);
            return `hsl(${h}, 80%, 65%)`;
        };

        const getWordTypeColor = (type) => {
            const predefined = {
                'Verbe': '#ff5555',
                'Nom': '#55aaff',
                'Adjectif': '#ffdd55',
                'Adverbe': '#bb55ff',
                'Pronom': '#55ffaa'
            };
            return predefined[type] || '#ffffff';
        };

        const getSrsColor = (level) => {
            const srsPalette = {
                0: '#ff4444', // Red (New/Failed)
                1: '#ff6600', // Orange-Red
                2: '#ff9900', // Orange
                3: '#ffcc00', // Amber
                4: '#ffff00', // Yellow
                5: '#ccff00', // Lime
                6: '#66ff00', // Green-Yellow
                7: '#33ff57', // Bright Green
                8: '#33ccff', // Sky Blue
                9: '#3357ff', // Deep Blue
            };
            if (level >= 9) return srsPalette[9];
            return srsPalette[Math.floor(level)] || srsPalette[0];
        };

        const now = new Date();
        const oneDay = 24 * 60 * 60 * 1000;

        const checkDate = (dateStr, filter) => {
            if (filter === 'all') return true;
            if (filter === 'never') return !dateStr;
            if (!dateStr) return false;

            const date = new Date(dateStr);
            const diffTime = Math.abs(now - date);
            const diffDays = Math.ceil(diffTime / oneDay);

            if (filter === 'today') return diffDays <= 1;
            if (filter === 'week') return diffDays <= 7;
            if (filter === 'month') return diffDays <= 30;
            return true;
        };

        wordsData.forEach(item => {
            // Helper: get active meaning from flashcard_infos
            const fi = item.flashcard_infos || {};
            const meanings = fi.meanings || [];
            const activeIdx = item.active_meaning_index || 0;
            const activeMeaning = meanings[activeIdx] || meanings[0] || fi;

            // Apply filtering
            if (filters.cluster !== 'all' && item.cluster_id != filters.cluster) return;

            // Type filter: check active meaning's word_type
            if (filters.type !== 'all') {
                const wordType = activeMeaning.word_type || fi.word_type || '';
                if (wordType !== filters.type) return;
            }

            // Add Date Filter
            if (!checkDate(item.add_date, filters.addDate)) return;

            // Review Date Filter
            if (!checkDate(item.last_review_date, filters.reviewDate)) return;

            // SRS Level Filter
            if (filters.srsLevel !== 'all') {
                const level = item.srs_level || 0;
                if (filters.srsLevel === '0' && level !== 0) return;
                if (filters.srsLevel === '1-3' && (level < 1 || level > 3)) return;
                if (filters.srsLevel === '4-6' && (level < 4 || level > 6)) return;
                if (filters.srsLevel === '7+' && level < 7) return;
            }

            // Component filter: check all meanings' components
            if (filters.component) {
                const comp = filters.component;
                let isMatch = item.word.thai === comp;
                if (!isMatch) {
                    for (const m of meanings) {
                        const comps = m.components || [];
                        for (const c of comps) {
                            if (typeof c === 'object' && c.word_thai === comp) { isMatch = true; break; }
                            if (typeof c === 'string' && c === comp) { isMatch = true; break; }
                        }
                        if (isMatch) break;
                    }
                }
                if (!isMatch) return;
            }

            // Search filter
            if (filters.search) {
                const q = filters.search;
                const thai = (item.word.thai || '').toLowerCase();
                const rom = (fi.romanization || '').toLowerCase();
                // Search across all meanings
                let frenchMatch = false;
                for (const m of meanings) {
                    if ((m.meaning_french || '').toLowerCase().includes(q)) { frenchMatch = true; break; }
                }

                if (!thai.includes(q) && !frenchMatch && !rom.includes(q)) {
                    return;
                }
            }

            const div = document.createElement('div');
            div.className = 'label';
            
            let color = '#ffffff';
            if (filters.colorMapping === 'srs') {
                color = getSrsColor(item.srs_level || 0);
            } else if (filters.colorMapping === 'word_type') {
                const wordType = activeMeaning.word_type || fi.word_type || '';
                color = getWordTypeColor(wordType);
            } else {
                color = stringToColor(item.cluster_id ? item.cluster_id.toString() : '');
            }
            
            div.style.color = color;
            div.style.boxShadow = `0 0 10px ${color}44`;
            div.textContent = item.word.thai;
            div.style.pointerEvents = 'auto';
            div.style.touchAction = 'none'; // Prevent browser gestures on labels

            // Google Earth-style: short tap = select word, drag/long press = rotate globe
            this._attachGesture(div, item);

            const label = new CSS2DObject(div);
            // Coordinates from API are normalized (-1 to 1), scale to galaxy size
            const x = (item.x || 0) * this.scaleFactor;
            const y = (item.y || 0) * this.scaleFactor;
            const z = (item.z || 0) * this.scaleFactor;
            label.position.set(x, y, z);

            this.scene.add(label);
            this.labels.push(label);
        });

        if (this.labels.length === 0 && wordsData.length > 0) {
            console.warn("All words filtered out or missing coordinates");
        }
    }
}
