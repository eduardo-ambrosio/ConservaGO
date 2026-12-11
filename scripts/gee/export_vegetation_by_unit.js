// Run in the Google Earth Engine Code Editor.
// Exports MapBiomas native-vegetation area (ha) by conservation unit and year.

var UNITS_ASSET = 'projects/meta-514311/assets/units_go_v3';
var COVERAGE_ASSET =
  'projects/mapbiomas-public/assets/brazil/lulc/collection11/mapbiomas_brazil_collection11_coverage_v3';

var units = ee.FeatureCollection(UNITS_ASSET);
var coverage = ee.Image(COVERAGE_ASSET);
var years = ee.List.sequence(1985, 2025);

// Native vegetation classes relevant to Goiás in the MapBiomas Collection 11 legend:
// 3 forest formation, 4 savanna formation, 6 flooded forest, 7 flooded savanna,
// 11 wetland, 12 grassland formation, and 77 herbaceous/shrub formation.
// Pasture (15) and planted forest (9) are intentionally excluded.
var nativeVegetationClasses = [3, 4, 6, 7, 11, 12, 77];

function vegetationMask(classification) {
  var mask = classification.eq(nativeVegetationClasses[0]);
  nativeVegetationClasses.slice(1).forEach(function(classCode) {
    mask = mask.or(classification.eq(classCode));
  });
  return mask;
}

var testUnit = ee.Feature(units.first());
var testClassification = coverage.select('classification_2025');
var testAreaHa = ee.Image.pixelArea()
  .divide(10000)
  .updateMask(vegetationMask(testClassification))
  .rename('native_vegetation_ha');

print('Unit count', units.size());
print('First unit name', testUnit.get('name'));
print('First unit boundary area (ha)', testUnit.geometry().area(1).divide(10000));
print('First unit native vegetation (ha), 2025', testAreaHa.reduceRegion({
  reducer: ee.Reducer.sum(),
  geometry: testUnit.geometry(),
  crs: testClassification.projection(),
  scale: 30,
  maxPixels: 2e7,
  tileScale: 4
}));

var annualAreas = ee.FeatureCollection(years.map(function(yearValue) {
  var year = ee.Number(yearValue).toInt();
  var bandName = ee.String('classification_').cat(year.format('%d'));
  var classification = coverage.select(bandName);

  var areaHa = ee.Image.pixelArea()
    .divide(10000)
    .updateMask(vegetationMask(classification))
    .rename('native_vegetation_ha');

  return areaHa.reduceRegions({
    collection: units,
    reducer: ee.Reducer.sum(),
    crs: classification.projection(),
    scale: 30,
    maxPixelsPerRegion: 2e7,
    tileScale: 4
  }).map(function(feature) {
    var area = ee.Algorithms.If(
      ee.Algorithms.IsEqual(feature.get('sum'), null),
      0,
      feature.get('sum')
    );
    return ee.Feature(null, {
      id: feature.get('id'),
      name: feature.get('name'),
      sphere: feature.get('sphere'),
      year: year,
      boundary_ha: feature.geometry().area(1).divide(10000),
      native_vegetation_ha: area
    });
  });
})).flatten();

print('Expected annual rows', annualAreas.size());
print('Preview', annualAreas.limit(5));

Export.table.toDrive({
  collection: annualAreas,
  description: 'conservago_vegetation_by_unit_1985_2025_v2',
  fileNamePrefix: 'conservago_vegetation_by_unit_1985_2025_v2',
  fileFormat: 'CSV',
  selectors: ['id', 'name', 'sphere', 'year', 'boundary_ha', 'native_vegetation_ha']
});
