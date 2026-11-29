// Friendly feedback when a dashboard HTMX request fails, instead of nothing happening.
(function () {
    function showError(text) {
      const region = document.getElementById("messages"); // role="status", so screen readers announce it
      if (!region) return;
      const box = document.createElement("div");
      box.className = "mt-6 border border-terracotta-deep bg-ivory px-5 py-4 text-[15px] text-charcoal";
      box.textContent = text;
      region.replaceChildren(box);
    }
  
    document.addEventListener("htmx:responseError", (event) => {
      const status = event.detail.xhr.status;
      showError(
        status === 403
          ? "You don't have permission to do that."
          : "Something went wrong on our side. Please try again."
      );
    });
  
    document.addEventListener("htmx:sendError", () => {
      showError("Couldn't reach the server. Check your connection and try again.");
    });
  })();