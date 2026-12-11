/*
 * Where you live: for a country with a known list (#place-options, from place_options.py), region and city are
 * picked from lists, the cities following the region; "Other city" brings back the text box. Other countries keep
 * the text boxes. The text inputs stay the fields that are posted; the lists only fill them in.
 */
(function () {
  "use strict";

  var dataNode = document.getElementById("place-options");
  var labelsNode = document.getElementById("place-labels");
  var country = document.querySelector("[data-place-country]");
  var regionInput = document.querySelector("[data-place-region]");
  var cityInput = document.querySelector("[data-place-city]");
  if (!dataNode || !country || !regionInput || !cityInput) return;
  var places = JSON.parse(dataNode.textContent);
  var labels = labelsNode ? JSON.parse(labelsNode.textContent) : {};
  var OTHER = "__other__";

  function labelFor(input) {
    return document.querySelector('label[for="' + input.id + '"]');
  }

  function makeSelect(input) {
    var select = document.createElement("select");
    select.className = "form-select";
    select.id = input.id + "_list";
    input.parentNode.insertBefore(select, input);
    return { input: input, select: select, label: labelFor(input) };
  }

  var region = makeSelect(regionInput);
  var city = makeSelect(cityInput);

  function fill(select, names, value, other) {
    select.textContent = "";
    var options = [["", labels.choose || "—"]];
    names.forEach(function (name) { options.push([name, name]); });
    if (value && names.indexOf(value) === -1 && !other) options.push([value, value]);  // keep what's saved
    if (other) options.push([OTHER, labels.other || "Other…"]);
    options.forEach(function (pair) {
      var option = document.createElement("option");
      option.value = pair[0];
      option.textContent = pair[1];
      select.appendChild(option);
    });
  }

  // Show the list (with the text box under it only for "Other city"), or just the text box.
  function show(part, list, typing) {
    part.select.hidden = !list;
    part.select.disabled = !list;
    part.input.hidden = list && !typing;
    if (part.label) part.label.htmlFor = list ? part.select.id : part.input.id;
    if (list && typing) part.input.placeholder = labels.otherPlaceholder || "";
  }

  function showCity(regions, keepValue) {
    if (regions && !region.input.value) {  // a list waiting for the region
      city.input.value = "";
      fill(city.select, [], "", false);
      city.select.options[0].textContent = labels.regionFirst || "—";
      show(city, true, false);
      city.select.disabled = true;
      return;
    }
    var cities = regions && regions[region.input.value];
    if (!cities) {
      show(city, false, true);
      return;
    }
    var value = keepValue ? city.input.value : "";
    if (!keepValue) city.input.value = "";
    fill(city.select, cities, value, true);
    var typed = value && cities.indexOf(value) === -1;
    city.select.value = typed ? OTHER : value;
    show(city, true, typed);
  }

  function showCountry(keepValues) {
    var regions = places[country.value];
    if (!keepValues) {
      region.input.value = "";
      city.input.value = "";
    }
    if (!regions) {
      show(region, false, true);
      show(city, false, true);
      return;
    }
    var names = Object.keys(regions);
    if (keepValues && !region.input.value && city.input.value) {  // a saved city without its region
      var found = names.filter(function (name) { return regions[name].indexOf(city.input.value) !== -1; })[0];
      if (!found) {  // keep the city as it was typed
        fill(region.select, names, "", false);
        show(region, true, false);
        show(city, false, true);
        return;
      }
      region.input.value = found;
    }
    fill(region.select, names, region.input.value, false);
    region.select.value = region.input.value;
    show(region, true, false);
    showCity(regions, keepValues);
  }

  country.addEventListener("change", function () { showCountry(false); });
  region.select.addEventListener("change", function () {
    region.input.value = region.select.value;
    showCity(places[country.value], false);
  });
  city.select.addEventListener("change", function () {
    var typing = city.select.value === OTHER;
    city.input.value = typing ? "" : city.select.value;
    show(city, true, typing);
    if (typing) city.input.focus();
  });

  showCountry(true);
})();
