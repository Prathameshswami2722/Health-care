"use strict";
const list = document.getElementById("operations");
function element(name, text, parent) {
  const node = document.createElement(name);
  if (text) node.textContent = text;
  parent.append(node);
  return node;
}
async function start() {
  const schema = await fetch("/openapi.json").then(response => response.json());
  list.replaceChildren();
  for (const [path, verbs] of Object.entries(schema.paths)) {
    for (const [method, item] of Object.entries(verbs)) {
      const details = element("details", null, list);
      details.className = "card";
      element("summary", method.toUpperCase() + " " + path + " · " + item.summary, details);
      const form = element("form", null, details);
      form.className = "stack";
      const parameters = {};
      for (const parameter of item.parameters || []) {
        const label = element("label", parameter.name, form);
        label.className = "field";
        parameters[parameter.name] = element("input", null, label);
        parameters[parameter.name].required = true;
      }
      const label = element("label", method === "get" ? "Query string" : "JSON body", form);
      label.className = "field";
      let input;
      if (method === "get" || item.requestBody) {
        input = element(method === "get" ? "input" : "textarea", null, label);
        if (method !== "get") input.value = "{}";
      } else label.remove();
      const button = element("button", "Run request", form);
      button.className = "btn primary";
      const result = element("pre", "", form);
      result.className = "code";
      result.setAttribute("aria-live", "polite");
      form.onsubmit = async event => {
        event.preventDefault();
        button.disabled = true;
        try {
          let target = path.replace(/\{(\w+)\}/g, (_, key) => encodeURIComponent(parameters[key].value));
          if (method === "get" && input.value.trim()) target += "?" + new URLSearchParams(input.value.trim());
          const data = item.requestBody ? JSON.stringify(JSON.parse(input.value)) : undefined;
          const response = await fetch(target, {method: method.toUpperCase(), body: data, headers: data ? {"Content-Type":"application/json"} : {}});
          const isJSON = (response.headers.get("content-type") || "").includes("json");
          const text = isJSON ? JSON.stringify(await response.json(), null, 2) : "Binary response. Use the platform download link.";
          result.textContent = response.status + "\n" + text;
        } catch (error) {
          result.textContent = error.message;
        } finally {
          button.disabled = false;
        }
      };
    }
  }
}
start().catch(error => { list.textContent = error.message; });
