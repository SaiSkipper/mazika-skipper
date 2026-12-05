/* Turns each image upload field into a drop area with a preview of the chosen
   (or current) image, labelled in the page's language. Without JavaScript the
   browser's own file field is left as it is. */
(function () {
  var ar = document.documentElement.lang === "ar";
  var text = {
    choose: ar ? "اختر صورة" : "Choose an image",
    change: ar ? "غيّر الصورة" : "Change image",
    hint: ar ? "اسحبها لهون أو اضغط للاختيار. JPG أو PNG أو WebP، حتى 8 ميغابايت." : "Drop it here or click to browse. JPG, PNG or WebP, up to 8 MB."
  };

  document.querySelectorAll('input[type="file"][accept^="image"]').forEach(function (input) {
    var holder = input.parentElement;
    var current = holder.querySelector("a[href]");
    var clear = holder.querySelector('input[type="checkbox"]');
    var clearLabel = clear && holder.querySelector('label[for="' + clear.id + '"]');

    var zone = document.createElement("label");
    zone.className = "upload";
    zone.htmlFor = input.id;

    var thumb = document.createElement("span");
    thumb.className = "upload-thumb";
    var img = document.createElement("img");
    img.alt = "";
    thumb.appendChild(img);

    var copy = document.createElement("span");
    copy.className = "upload-copy";
    var title = document.createElement("b");
    var hint = document.createElement("small");
    hint.textContent = text.hint;
    copy.appendChild(title);
    copy.appendChild(hint);

    zone.appendChild(thumb);
    zone.appendChild(copy);

    function show(src) {
      if (src) { img.src = src; zone.classList.add("has-image"); title.textContent = text.change; }
      else { img.removeAttribute("src"); zone.classList.remove("has-image"); title.textContent = text.choose; }
    }
    show(current ? current.href : null);

    // Django's "Currently: … Change:" wording and line break are replaced by the zone.
    Array.prototype.slice.call(holder.childNodes).forEach(function (node) {
      if ((node.nodeType === 3 && node.textContent.trim()) || node.nodeName === "BR") node.remove();
    });
    if (current) current.remove();

    input.classList.add("upload-input");
    input.parentNode.insertBefore(zone, input);
    zone.appendChild(input);
    if (clear && clearLabel) {
      var clearRow = document.createElement("span");
      clearRow.className = "upload-clear";
      clearRow.appendChild(clear);
      clearRow.appendChild(clearLabel);
      zone.parentNode.insertBefore(clearRow, zone.nextSibling);
    }

    input.addEventListener("change", function () {
      var file = input.files && input.files[0];
      if (!file) return;
      title.textContent = file.name;
      var reader = new FileReader();
      reader.onload = function () { img.src = reader.result; zone.classList.add("has-image"); };
      reader.readAsDataURL(file);
      if (clear) clear.checked = false;
    });
    ["dragenter", "dragover"].forEach(function (type) {
      zone.addEventListener(type, function (event) { event.preventDefault(); zone.classList.add("is-over"); });
    });
    ["dragleave", "drop"].forEach(function (type) {
      zone.addEventListener(type, function () { zone.classList.remove("is-over"); });
    });
    zone.addEventListener("drop", function (event) {
      event.preventDefault();
      if (event.dataTransfer.files.length) {
        input.files = event.dataTransfer.files;
        input.dispatchEvent(new Event("change"));
      }
    });
  });
})();
