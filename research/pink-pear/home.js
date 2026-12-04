"use strict";

if (["#topics", "#journal", "#sources"].includes(window.location.hash)) {
  window.location.replace(new URL(`hub.html${window.location.hash}`, window.location.href));
}
