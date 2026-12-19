# Project Name: Pittsburgh GIS Tree Data Project and Web Visualization

# Overview

I am a volunteer for the Squirrel Hill Urban Coalition tree committee (https://shuc.org/about-us/committees/parks-and-open-space-committee/). As a neighborhood non-profit in Pittsburgh, we promote the health of tree canopy in Squirrel Hill and the greater Pittsburgh area.

My goal is to use GIS data on the tree canopy to create a web map based visualization of the Allegheny tree canopy and how it changed across the 2015, 2020 and 2025 canopy surveys. There are two main parts to the project, the GIS data synthesis and the web visualization.

## GIS data synthesis

I want to use existing GIS data sources and shape files to synthesize the data into different tree visualization layers. This is a one-time operation per survey to generate the data that will be displayed on the web (first run for the 2015–2020 survey, re-run when the 2025 survey arrived). I want the data synthesis to be scripted (e.g. python) and reproducible so that I can publish the methodology to github for others to use.

## Web visualization

I want to publish a map-based visualization on the web that will let community members zoom and search around the data to find areas of interest and understand the tree canopy health for that area. 

# Technical requirements

## Preferred software environment

1. Operating system of GIS data synthesis \= Linux  
2. GIS toolkit and application \= QGIS 3.44  
3. Programming language for data analysis=Python 3  
4. Web framework \= React  
5. Web map framework \= MapLibre GL JS with react-map-gl  
6. Web hosting \= The output of the web visualization should be static HTML, Javascript, etc that can be loaded onto a basic web server without the need for a database or server-side components.

## Source data

The source GIS data is as follows

* Directory: source-gis-data/TreeCanopyChange\_2015\_2020\_AlleghenyCounty.gdb  
  * This contains shapes and attributes for the tree survey and associated Allegheny county showing tree canopy loss, gain or no change between 2015 and 2020\.  
  * Layers:  
    * Municipal\_Boundaries\_2020  
    * Boundary\_AlleghenyCounty  
    * Grid\_2000ft\_AlleghenyCounty  
    * Pittsburgh\_Neighborhoods  
    * Parks\_County  
    * Parks\_Municipal  
    * City\_Council\_Districts  
    * County\_Council\_Districts  
    * Voting\_Districts  
    * Watersheds  
    * Watersheds\_Rivers  
    * Watersheds\_Storm  
    * Parcels\_AlleghenyCounty  
    * Census\_BlockGroups2020  
    * TreeCanopy\_2020\_AlleghenyCounty  
    * TreeCanopyChange\_2015\_2020\_AlleghenyCounty  
    * TreeCanopyGains  
* Directory: source-gis-data/PittsburghRoads/p20/context.gdb  
  * This contains shapes for each street in the city of Pittsburgh.
* Directory: public-gis-data/streets  
  * Allegheny County street centerlines (public PASDA download). This is what the street buffer is built from, so streets cover the whole county.
* Directory: source-gis-data/2025Survey/TreePittsburghTKCAnalysis.gdb  
  * The 2025 tree canopy survey, produced by Davey Resource Group for Tree Pittsburgh from 2025 aerial imagery. It was mapped with a different method (AI land cover classification, 95.4% overall accuracy) than the 2015 and 2020 surveys.  
  * Used by this project:  
    * Canopy2015, Canopy2020, Canopy2025 – 1-ft canopy / no-canopy rasters for each survey year. All gain/loss shown in the web visualization is derived from these three rasters.  
  * Delivered but not used: boundary layers with precomputed canopy acres (neighborhoods, municipalities, council districts, census tracts, block groups, parcels), TreeSegmentation, PriorityPlantingAreas, VacantSites, and rasters for land cover, tree stress, land surface temperature, air and water quality, stormwater rank and the source imagery. The large unused rasters have been removed from the local copy to save disk space (the full delivery is on a backup drive).  
  * There is no 2010 data in this delivery, so the comparison starts at 2015.

## GIS parameters

* When defining the zone for street trees, assume it is 50 feet on either side of the center of the street  
* Assume a mature tree has a canopy area of at least 0.04 acres and 2+ mature trees have a canopy area of greater than 0.07 acres  
* Gain/loss is calculated for three time periods: 2015–2020, 2020–2025 and 2015–2025. Each period compares the canopy raster of its start year with the raster of its end year, so all three periods are computed the same way. Boundaries, land areas and the street buffer are the same in every period.  
* The gain/loss change class field values map as follows (start and end being the two survey years of the selected period):  
  * 1 \= No Change to the tree canopy between start and end  
  * 2 \= A gain in canopy between start and end  
  * 3 \= A loss in canopy between start and end  
* Because the 2025 survey used a different mapping method, some of the change measured to 2025 is disagreement between methods and not trees gained or lost. To limit this, individual mature tree loss/gain shapes ignore changes narrower than about 7 feet (mostly crown-edge differences). The area statistics are not filtered. The visualization must tell the user about this caveat.  
* Every individual loss/gain shape records which pair of consecutive surveys it changed between (2015–2020 or 2020–2025). In the 2015–2025 period the 2020 survey decides which.  
* There are two methods of calculating the gain/loss areas for analysis and visualization. Calculate both and let the user select which to view:  
  * (1) Gain/loss % with respect to the size of the area of interest. For example if calculating with respect to a neighborhood area of interest of size 10 acres with a canopy size of 3 acres at the start of the period and 1 acre at the end. The canopy loss would be 20% (2 acres lost in a neighborhood of 10 acres).   
  * (2) Gain/loss % with respect to the tree canopy area at the start of the selected period (2015 or 2020). For the same example the canopy loss would be 66% (2 acres lost from a starting canopy of 3 acres).   
  * In addition, show total canopy coverage at the end of the period as a % of the area of interest.  
* For the GIS data analysis and synthesis, make the incremental output of each step in the analysis process able to be opened and displayed as a layer in QGIS. This way it can be visually inspected incrementally for accuracy and as an audit to the process.

## Web Visualization Use Cases / Features

1. User opens the website and sees a map of Pittsburgh (e.g. OpenStreetMap) with the tree canopy gain/loss regions overlaid on top of it.  
2. User can choose the time period to view: 2020–2025 (shown by default), 2015–2020 or 2015–2025. Every statistic, ranking, legend and overlay follows the selected period, and the period is part of shareable links. Links shared before the 2025 survey was added open as 2015–2020.  
3. Provide layers to view the canopy loss (both methods) by different segmentations. For each segmentation, the user can display the borders, search for a segment by name, select the canopy loss method (relative to size of segment or relative to size of the canopy at the start of the period) and show the canopy gain/loss. Provide segment layers for the following:  
   1. Pittsburgh\_Neighborhoods  
   2. Municipal\_Boundaries\_2020  
   3. Parks\_County  
   4. Parks\_Municipal  
   5. City\_Council\_Districts  
   6. County\_Council\_Districts  
   7. Census tracts  
4. Provide the option to limit the above view of gain/losses to “street trees” which only includes the buffer area within 50 feet of the center of a street.  
5. Provide the option to view a street layer which uses the street shapes with a 50 foot buffer on either side of the center of the street (100 foot width total) and calculates the same % loss areas as the primary segments above. Allow the user to search for a street of interest and highlight it on the map.
6. When the user selects a segment, show its canopy coverage in all three survey years as a small trend chart, alongside the statistics for the selected period.  
7. Show individual mature tree losses and gains as shapes on the map, and optionally the full canopy (no change / gain / loss). Colour them by when the change happened so the two halves of the decade can be told apart in the 2015–2025 view: lighter shades for 2015–2020, darker shades for 2020–2025 (red for loss; green for individual gains, blue for gains in the full canopy layer).  
8. Clicking a loss or gain shape opens a before/after Google Street View comparison. The "before" image should predate the survey interval in which that shape changed.  
9. Explain in the help dialog that the 2025 canopy was mapped with a different method and that small changes should be treated with caution.
