/**
 * Frontend Logic for Deep Scraper Integration
 * Handles quality-priority player loading and direct link assignment.
 */

async def loadMovieDetails(movieName) {
    const apiUrl = `https://your-railway-app-url.up.railway.app/get-telegram-movie?name=${encodeURIComponent(movieName)}`;

    try {
        const response = await fetch(apiUrl);
        const data = await response.json();

        if (data.status === "success" && data.results.length > 0) {
            const topResult = data.results[0];
            const allLinks = topResult.links;

            // 1. ASYNC PLAYER LOADING (Priority: MovieLinkBD > TheMovieBox)
            const playerFrame = document.getElementById('movie-player');
            let playerLoaded = false;

            // Priority 1: MovieLinkBD
            const movielinkSource = data.results.find(r => r.stream_provider.includes('movielinkbd'));
            if (movielinkSource) {
                playerFrame.src = movielinkSource.stream_provider + '/player/' + movieName.replace(/ /g, '-').toLowerCase();
                playerLoaded = true;
            }

            // Priority 2: Fallback to TheMovieBox if MovieLinkBD not found or failed
            if (!playerLoaded) {
                const movieboxSource = data.results.find(r => r.stream_provider.includes('themoviebox'));
                if (movieboxSource) {
                    playerFrame.src = movieboxSource.stream_provider + '/embed/' + movieName.replace(/ /g, '-').toLowerCase();
                    playerLoaded = true;
                }
            }

            if (!playerLoaded) {
                showPlayerError("Streaming currently unavailable for this movie.");
            }

            // 2. DIRECT DOWNLOAD BUTTON ASSIGNMENT
            const btn1 = document.getElementById('download-server-1');
            const btn2 = document.getElementById('download-server-2');

            if (allLinks.length >= 1) {
                btn1.href = allLinks[0];
                btn1.innerText = "Download Server 1 (Fast)";
            } else {
                btn1.href = "#";
                btn1.innerText = "Server Offline / Link Unavailable";
            }

            if (allLinks.length >= 2) {
                btn2.href = allLinks[1];
                btn2.innerText = "Download Server 2 (Fast)";
            } else {
                btn2.href = "#";
                btn2.innerText = "Server Offline / Link Unavailable";
            }

        } else {
            showPlayerError("No sources found for this movie.");
        }
    } catch (error) {
        console.error("Scraper Error:", error);
        showPlayerError("Connection error. Please try again later.");
    }
}

function showPlayerError(message) {
    const container = document.getElementById('player-container');
    container.innerHTML = `<div class="error-msg">${message}</div>`;
}
