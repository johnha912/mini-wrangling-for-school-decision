// Custom AG Grid cell renderers; dash-ag-grid picks these up from assets/ by name.
var dagcomponentfuncs = (window.dashAgGridComponentFunctions =
  window.dashAgGridComponentFunctions || {});

// University name linking to its website (row field `url`) in a new tab.
dagcomponentfuncs.UniversityLink = function (props) {
  if (!props.data.url) {
    return props.value;
  }
  return React.createElement(
    "a",
    { href: props.data.url, target: "_blank", rel: "noopener noreferrer" },
    props.value
  );
};
