const searchInput = document.querySelector("#people-search");
const personCards = [...document.querySelectorAll(".person-card")];
const emptySearch = document.querySelector("#empty-search");

if (searchInput && emptySearch) {
    searchInput.addEventListener("input", () => {
        const query = searchInput.value
            .trim()
            .toLocaleLowerCase("fr")
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "");
        let visibleCount = 0;

        for (const card of personCards) {
            const name = card.dataset.search
                .toLocaleLowerCase("fr")
                .normalize("NFD")
                .replace(/[\u0300-\u036f]/g, "");
            const isVisible = name.includes(query);
            card.hidden = !isVisible;
            if (isVisible) {
                visibleCount += 1;
            }
        }

        emptySearch.hidden = visibleCount > 0 || query.length === 0;
    });
}
