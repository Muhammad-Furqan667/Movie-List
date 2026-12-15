import { useCallback, useState } from "react";
import "../index.css";
import { useMovies } from "./useMovies";
import { useLocalStorageState } from "./useLocalStorage";
import { NavBar, Search, NumResult } from "./NavBar";
import { Main, Box, MovieList, MovieDetails } from "./Main";
import { WatchedSummary, WatchedmovieList } from "./Watched";
import { ForYouPanel } from "./Recommendations";
import { Loader, ErrorMessage, Tabs } from "./ui";

const RIGHT_TABS = [
  { id: "watched", label: "Watched" },
  { id: "for-you", label: "For You" },
];

export default function App() {
  const [query, setQuery] = useState("");
  const [selectedID, setSelectedID] = useState(null);
  const [rightTab, setRightTab] = useState("watched");
  const { movies, total, isLoading, error } = useMovies(query);

  const [watched, setWatched] = useLocalStorageState([], "watched");
  const [favouriteGenres, setFavouriteGenres] = useLocalStorageState([], "favouriteGenres");

  function handleSelectMovie(id) {
    setSelectedID((selectedID) => (id === selectedID ? null : id));
  }

  const handleCloseMovie = useCallback(() => setSelectedID(null), []);

  function handleAddWatched(movie) {
    setWatched((watched) => [...watched, movie]);
  }

  function handleDeleteWatched(id) {
    setWatched((watched) => watched.filter((movie) => movie.imdbID !== id));
  }

  return (
    <>
      <NavBar>
        <Search query={query} setQuery={setQuery} />
        <NumResult movies={movies} total={total} />
      </NavBar>

      <Main>
        <Box>
          {isLoading && <Loader />}
          {!isLoading && !error && (
            <MovieList movies={movies} onSelectMovie={handleSelectMovie} />
          )}
          {error && <ErrorMessage message={error} />}
        </Box>

        <Box>
          {selectedID ? (
            <MovieDetails
              key={selectedID}
              selectedID={selectedID}
              onCloseMovie={handleCloseMovie}
              onSelectMovie={handleSelectMovie}
              onAddWatched={handleAddWatched}
              watched={watched}
            />
          ) : (
            <>
              <Tabs
                tabs={RIGHT_TABS}
                value={rightTab}
                onChange={setRightTab}
                label="Your movies"
              />
              {rightTab === "watched" ? (
                <div role="tabpanel" id="panel-watched" aria-labelledby="tab-watched">
                  <WatchedSummary watched={watched} />
                  <WatchedmovieList
                    watched={watched}
                    onDelete={handleDeleteWatched}
                  />
                </div>
              ) : (
                <ForYouPanel
                  watched={watched}
                  genres={favouriteGenres}
                  onGenresChange={setFavouriteGenres}
                  onSelectMovie={handleSelectMovie}
                />
              )}
            </>
          )}
        </Box>
      </Main>
    </>
  );
}
